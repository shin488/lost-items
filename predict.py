from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher
import math
import unicodedata

from constants import (
    DEFAULT_TENDENCIES,
    RWR_ALPHA,
    RWR_ITERATIONS,
    RWR_CONVERGENCE,
    LOC_SIM_THRESHOLD,
    LOC_SIM_DECAY,
    LOC_TEMPORAL_WEIGHT,
    LOC_TEMPORAL_BASE,
    RECENCY_HALFLIFE_DAYS,
    DOW_WEIGHTS,
    DOW_OTHER,
    HOUR_SIGMA_SQ,
    RELATED_SCORE_THRESHOLD,
    NAME_ALIASES,
    MATCH_EXACT,
    MATCH_ALIAS,
    MATCH_PREFIX,
    MATCH_SUBSTRING,
    PREDICT_SIM_FLOOR,
    PREDICT_DIRECT_WEIGHT,
    PREDICT_RWR_WEIGHT,
    BACKOFF_FULL_WEIGHT,
    BACKOFF_RF_WEIGHT,
    BACKOFF_ROOM_WEIGHT,
    FLOORPLAN_CANDIDATE_LIMIT,
    PERSON_WEIGHT_SELF,
    PERSON_WEIGHT_UNSPEC,
    PERSON_WEIGHT_OTHER,
    FINDER_MATCH_BOOST,
    FINDER_OTHER_FACTOR,
)
from utils import fuzzy_match, parse_dt


def get_default_tendencies(query):
    for name, places in DEFAULT_TENDENCIES.items():
        if fuzzy_match(query, name):
            total = len(places)
            return [(p, 1, 100 / total, i == 0) for i, p in enumerate(places)]
    return None


def _norm_name(s):
    """名前比較用の正規化（NFKC・小文字化・空白除去）。"""
    t = unicodedata.normalize("NFKC", (s or "")).strip().lower()
    return "".join(t.split())


# 別名グループ（正規化名の集合）を構築する
_ALIAS_GROUPS = []
for _canon, _aliases in NAME_ALIASES.items():
    _ALIAS_GROUPS.append({_norm_name(_canon)} | {_norm_name(a) for a in _aliases})


def _alias_equivalent(a, b):
    na, nb = _norm_name(a), _norm_name(b)
    if na == nb:
        return True
    return any(na in g and nb in g for g in _ALIAS_GROUPS)


def name_match_score(query, name):
    """アイテム名のマッチ度合いを段階スコアで返す（0 = マッチなし）。

    完全一致(3.0) > 別名一致(2.5) > 前方一致(2.0) > 部分一致(1.0) > 類似度(0〜1)。
    """
    q, t = _norm_name(query), _norm_name(name)
    if not q or not t:
        return 0.0
    if q == t:
        return MATCH_EXACT
    if _alias_equivalent(q, t):
        return MATCH_ALIAS
    if t.startswith(q) or q.startswith(t):
        return MATCH_PREFIX
    if q in t or t in q:
        return MATCH_SUBSTRING
    if min(len(q), len(t)) >= 3:
        ratio = SequenceMatcher(None, q, t).ratio()
        if ratio >= PREDICT_SIM_FLOOR:
            return ratio
    return 0.0


def _record_dt(r):
    return parse_dt(r.get("found_date") or "") or parse_dt(r.get("lost_date") or "")


def recency_weight(r, now=None):
    """直近の記録ほど重い重み（半減期 RECENCY_HALFLIFE_DAYS 日）。日時が無ければ 1.0。"""
    dt = _record_dt(r)
    if not dt:
        return 1.0
    now = now or datetime.now()
    age_days = max(0, (now - dt).days)
    return 0.5 ** (age_days / RECENCY_HALFLIFE_DAYS)


def person_weight(r, person=None):
    """人別の重み。なくした人（lost_by）が本人なら最優先、未指定は共有証拠として半分、別人記録は補助。

    見つけた人（found_by）が本人なら僅かにブーストする（見つけやすい場所の癖も参照する）。
    person が None のときは全員を 1.0（従来動作）。
    """
    if not person:
        return 1.0
    person = person.strip()
    loser = (r.get("lost_by") or "").strip()
    finder = (r.get("found_by") or "").strip()
    if loser == person:
        w = PERSON_WEIGHT_SELF
    elif not loser:
        w = PERSON_WEIGHT_UNSPEC
    else:
        w = PERSON_WEIGHT_OTHER
    if finder == person:
        w *= FINDER_MATCH_BOOST
    elif finder:
        w *= FINDER_OTHER_FACTOR
    return w


def record_weight(r, now=None, person=None):
    """直近性 × 人別 の合成重み。"""
    return recency_weight(r, now) * person_weight(r, person)


def build_name_to_category(records):
    name_to_cat = {}
    cat_counts = defaultdict(Counter)
    for r in records:
        name = r.get("name", "")
        cat = r.get("category", "")
        if name and cat:
            cat_counts[name][cat] += 1
    for name, counts in cat_counts.items():
        name_to_cat[name] = counts.most_common(1)[0][0]
    return name_to_cat


def _cat_parts(path):
    return [s.strip() for s in (path or "").split(" > ") if s.strip()]


def category_in_filter(record_cat, filter_cat):
    """階層カテゴリの絞り込み: 自分自身・子孫・祖先カテゴリの記録をマッチさせる。"""
    if not filter_cat:
        return True
    rp = _cat_parts(record_cat)
    fp = _cat_parts(filter_cat)
    if not rp or not fp:
        return False
    n = min(len(rp), len(fp))
    return rp[:n] == fp[:n]


def _category_related(a, b):
    """予測の同カテゴリ判定: 同一・祖先子孫、または大＞中まで一致する兄弟を関連とする。"""
    pa, pb = _cat_parts(a), _cat_parts(b)
    if not pa or not pb:
        return False
    if pa == pb:
        return True
    n = min(len(pa), len(pb))
    if pa[:n] == pb[:n]:
        return True
    return len(pa) >= 2 and len(pb) >= 2 and pa[:2] == pb[:2]


def build_item_loc_graph(records_slice, weighted=False, now=None, person=None):
    """アイテム⇄場所グラフ。weighted=True のとき直近性・人別で重み付けする。"""
    item_to_loc = defaultdict(Counter)
    loc_to_item = defaultdict(Counter)
    for r in records_slice:
        name = r.get("name", "")
        loc = r.get("location", "")
        if name and loc:
            w = record_weight(r, now, person) if weighted else 1
            item_to_loc[name][loc] += w
            loc_to_item[loc][name] += w
    return item_to_loc, loc_to_item


def build_loc_sim_graph(records_slice):
    loc_items = defaultdict(set)
    for r in records_slice:
        loc = r.get("location", "")
        name = r.get("name", "")
        if loc and name:
            loc_items[loc].add(name)
    locs = list(loc_items.keys())
    graph = defaultdict(dict)
    for i, l1 in enumerate(locs):
        for l2 in locs[i + 1 :]:
            inter = loc_items[l1] & loc_items[l2]
            union = loc_items[l1] | loc_items[l2]
            j = len(inter) / len(union) if union else 0
            if j >= LOC_SIM_THRESHOLD:
                graph[l1][l2] = j
                graph[l2][l1] = j
    return graph


def _split_loc(loc):
    """場所文字列を「部屋 > 家具 > スポット」に分解する（区切りゆれを吸収）。"""
    parts = [p.strip() for p in (loc or "").split(">") if p.strip()]
    room = parts[0] if parts else ""
    furn = parts[1] if len(parts) > 1 else ""
    spot = parts[2] if len(parts) > 2 else ""
    return room, furn, spot


def _canon_loc(loc):
    return " > ".join(p for p in _split_loc(loc) if p)


def _loc_parts(r):
    """記録から (room, furniture, spot) を得る。location_parts があれば優先。"""
    lp = r.get("location_parts") or {}
    if lp and (lp.get("room") or "").strip():
        return (
            (lp.get("room") or "").strip(),
            (lp.get("furniture") or "").strip(),
            (lp.get("spot") or "").strip(),
        )
    return _split_loc(r.get("location") or "")


def _build_direct_estimator(seeds_map, pool, now, person=None):
    """直接証拠の階層バックオフ推定器を作る。

    シード（マッチしたアイテム名）の記録から、場所の3階層
    （全体 / 部屋＞家具 / 部屋）の分布を直近性重み付きで数え、
    候補場所ごとに重み付き合成スコアを返す関数を返す。
    場所文字列を原子として扱わず、同じ部屋・同じ家具同士で
    スコアを共有できるため、スポット違いの分散に強くなる。
    """
    item_total = defaultdict(float)
    room_w = defaultdict(lambda: defaultdict(float))
    rf_w = defaultdict(lambda: defaultdict(float))
    full_w = defaultdict(lambda: defaultdict(float))
    for r in pool:
        name = r.get("name", "")
        loc = (r.get("location") or "").strip()
        if name not in seeds_map or not loc:
            continue
        w = record_weight(r, now, person)
        room, furn, _spot = _loc_parts(r)
        item_total[name] += w
        room_w[name][room] += w
        if furn:
            rf_w[name][(room, furn)] += w
        full_w[name][_canon_loc(loc)] += w

    seed_total = sum(seeds_map.values()) or 1.0
    p_room = defaultdict(float)
    p_rf = defaultdict(float)
    p_full = defaultdict(float)
    for name, sw in seeds_map.items():
        tot = item_total.get(name, 0.0)
        if tot <= 0:
            continue
        share = sw / seed_total
        for room, w in room_w[name].items():
            p_room[room] += share * w / tot
        for key, w in rf_w[name].items():
            p_rf[key] += share * w / tot
        for loc, w in full_w[name].items():
            p_full[loc] += share * w / tot

    def score(loc):
        room, furn, _spot = _split_loc(loc)
        pf = p_full.get(_canon_loc(loc), 0.0)
        if furn:
            if pf <= 0:
                # シード未記録のスポットは直接証拠では上げない
                # （同じ家具の別スポットが直接記録を追い越すのを防ぐ。
                #   その補完は RWR 側と間取り候補側が担う）
                return 0.0
            return (
                BACKOFF_FULL_WEIGHT * pf
                + BACKOFF_RF_WEIGHT * p_rf.get((room, furn), 0.0)
                + BACKOFF_ROOM_WEIGHT * p_room.get(room, 0.0)
            )
        return pf or p_room.get(room, 0.0)

    def room_affinity(loc):
        room, _furn, _spot = _split_loc(loc)
        return p_room.get(room, 0.0)

    return score, room_affinity


def _floorplan_candidate_locs(floorplan):
    """間取りデータから「部屋 > 家具」（家具なしセルは部屋のみ）の候補を作る。"""
    locs = []
    seen = set()
    for cell in (floorplan or {}).get("cells", []):
        room = (cell.get("room") or "").strip()
        furns = [
            (f.get("name") or "").strip()
            for f in cell.get("furniture", [])
            if (f.get("name") or "").strip()
        ]
        cands = [f"{room} > {fn}" if room else fn for fn in furns]
        if room and not furns:
            cands.append(room)
        for c in cands:
            if c and _canon_loc(c) not in seen:
                seen.add(_canon_loc(c))
                locs.append(c)
    return locs


def unified_predict(query_name, records, search_cat, fallback=None, floorplan=None, person=None):
    if not query_name:
        return None, ""

    def _default_tendencies():
        if fallback is not None:
            return fallback
        return get_default_tendencies(query_name)

    now = datetime.now()
    person = (person or "").strip() or None
    pool = records if not search_cat else [r for r in records if category_in_filter(r.get("category", ""), search_cat)]
    item_to_loc, loc_to_item = build_item_loc_graph(pool, weighted=True, now=now, person=person)
    loc_sim = build_loc_sim_graph(pool)

    if not item_to_loc:
        defaults = _default_tendencies()
        if defaults:
            return defaults, "一般的な傾向から予測（まだ記録がありません）"
        return [], ""

    # --- シード選択: マッチ度合いで重み付け（強いマッチが無ければ類似度マッチ） ---
    scored = {}
    for n in item_to_loc:
        sc = name_match_score(query_name, n)
        if sc > 0:
            scored[n] = sc
    strong = {n: s for n, s in scored.items() if s >= MATCH_SUBSTRING}
    seeds_map = strong if strong else scored
    has_direct = bool(strong)
    if not seeds_map:
        ntc = build_name_to_category(pool)
        best_name, best_score, q_cat = None, 0.0, None
        for n, c in ntc.items():
            sc = name_match_score(query_name, n)
            if sc > best_score:
                best_name, best_score, q_cat = n, sc, c
        if q_cat:
            seeds_map = {n: 1.0 for n in item_to_loc if _category_related(ntc.get(n, ""), q_cat)}
    seeds = list(seeds_map.keys())
    if not seeds:
        defaults = _default_tendencies()
        if defaults:
            return defaults, "一般的な傾向から予測（まだ記録がありません）"
        return [], ""

    seed_total = sum(seeds_map.values()) or 1.0
    seed_init = {s: seeds_map[s] / seed_total for s in seeds}

    # --- RWR（グラフ伝搬） ---
    item_scores = dict(seed_init)
    location_scores = defaultdict(float)

    for _ in range(RWR_ITERATIONS):
        nls = defaultdict(float)
        for item, sc in item_scores.items():
            if sc == 0:
                continue
            nbrs = item_to_loc.get(item, {})
            total = sum(nbrs.values())
            if total > 0:
                for loc, w in nbrs.items():
                    nls[loc] += sc * w / total
        for loc, sc in list(nls.items()):
            for sl, sj in loc_sim.get(loc, {}).items():
                nls[sl] += sc * sj * LOC_SIM_DECAY
        nis = defaultdict(float)
        for loc, sc in nls.items():
            nbrs = loc_to_item.get(loc, {})
            total = sum(nbrs.values())
            if total > 0:
                for item, w in nbrs.items():
                    nis[item] += sc * w / total
        for item in list(item_scores.keys()) + list(nis.keys()):
            nis[item] = (1 - RWR_ALPHA) * nis.get(item, 0)
        for s in seeds:
            nis[s] += RWR_ALPHA * seed_init[s]
        diff = sum(abs(nis.get(k, 0) - v) for k, v in item_scores.items())
        item_scores = nis
        location_scores = nls
        if diff < RWR_CONVERGENCE:
            break

    if not location_scores:
        defaults = _default_tendencies()
        if defaults:
            return defaults, "一般的な傾向から予測（まだ記録がありません）"
        return [], ""

    # --- 直接証拠（階層バックオフ）と融合 ---
    direct_score, room_affinity = _build_direct_estimator(seeds_map, pool, now, person=person)
    direct_vals = {loc: direct_score(loc) for loc in location_scores}
    direct_sum = sum(direct_vals.values())
    rwr_sum = sum(location_scores.values()) or 1.0
    combined = {}
    for loc, gs in location_scores.items():
        d = direct_vals.get(loc, 0.0) / direct_sum if direct_sum > 0 else 0.0
        combined[loc] = PREDICT_DIRECT_WEIGHT * d + PREDICT_RWR_WEIGHT * gs / rwr_sum

    # --- 間取り由来の候補（記録がまだ無い家具でも、既知の部屋なら候補に出す） ---
    if floorplan and direct_sum > 0:
        known = {_canon_loc(loc) for loc in combined}
        floor_cands = []
        for loc in _floorplan_candidate_locs(floorplan):
            if _canon_loc(loc) in known:
                continue
            # 部屋の親和度だけで小さく候補化する（直接記録より下に置く）
            s = room_affinity(loc)
            if s > 0:
                val = PREDICT_DIRECT_WEIGHT * BACKOFF_ROOM_WEIGHT * s / direct_sum
                floor_cands.append((loc, val))
        floor_cands.sort(key=lambda x: -x[1])
        for loc, val in floor_cands[:FLOORPLAN_CANDIDATE_LIMIT]:
            combined[loc] = val

    # --- 時刻バイアス（場所ごとの平均親和度で正規化し、頻度の二重カウントを防ぐ） ---
    cdow = now.weekday()
    chour = now.hour
    loc_temp_sum = Counter()
    loc_temp_cnt = Counter()
    canon_to_key = {}
    for k in combined:
        canon_to_key.setdefault(_canon_loc(k), k)
    for r in pool:
        loc = (r.get("location") or "").strip()
        if loc not in combined:
            loc = canon_to_key.get(_canon_loc(loc))
            if loc is None:
                continue
        dt = _record_dt(r)
        if not dt:
            continue
        ddiff = abs(dt.weekday() - cdow)
        ddiff = min(ddiff, 7 - ddiff)
        dw = DOW_WEIGHTS.get(ddiff, DOW_OTHER)
        hdiff = abs(dt.hour - chour)
        hdiff = min(hdiff, 24 - hdiff)
        hw = math.exp(-hdiff ** 2 / HOUR_SIGMA_SQ)
        weight = record_weight(r, now, person)
        loc_temp_sum[loc] += dw * hw * weight
        loc_temp_cnt[loc] += weight

    loc_temp_avg = {loc: loc_temp_sum[loc] / loc_temp_cnt[loc] for loc in loc_temp_cnt}
    if loc_temp_avg:
        mean_avg = sum(loc_temp_avg.values()) / len(loc_temp_avg)
    else:
        mean_avg = 1.0
    combined_temporal = {}
    for loc, gs in combined.items():
        if loc in loc_temp_avg and mean_avg > 0:
            tw = loc_temp_avg[loc] / mean_avg
        else:
            tw = 1.0
        combined_temporal[loc] = gs * (LOC_TEMPORAL_BASE + LOC_TEMPORAL_WEIGHT * min(tw, 3) / 3)
    combined = combined_temporal

    total = sum(combined.values())
    if total == 0:
        defaults = _default_tendencies()
        if defaults:
            return defaults, "一般的な傾向から予測（まだ記録がありません）"
        return [], ""

    results_list = []
    for loc, sc in sorted(combined.items(), key=lambda x: -x[1]):
        pct = sc / total * 100
        results_list.append((loc, round(sc, 1), pct, False))
    if results_list:
        mp = max(r[2] for r in results_list)
        results_list = [
            (l, w, p, (i == 0 and p == mp))
            for i, (l, w, p, _) in enumerate(results_list)
        ]

    n_related = len(
        [n for n, sc in item_scores.items() if n not in seeds_map and sc > RELATED_SCORE_THRESHOLD]
    )
    kind = "同カテゴリ" if not has_direct else "直接一致"
    ctx = f"グラフ伝搬（{kind}）: 起点{len(seeds)} + 関連{n_related}"
    if person:
        person_count = sum(
            1 for r in pool
            if (r.get("lost_by") or "").strip() == person
            and (r.get("location") or "").strip()
        )
        if person_count > 0:
            ctx += f" / {person}中心"
        else:
            ctx += f" / {person}の記録なし・全員で予測"
    return results_list, ctx
