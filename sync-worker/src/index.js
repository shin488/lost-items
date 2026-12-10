// lost-items 家族同期ワーカー
// 1つの家族（household）分のデータを KV に保存する最小の同期サーバー。
// - 合言葉は SHA-256 ハッシュで照合する（平文は保存しない）
// - push のたびに直前の状態をスナップショットとして保持（最大10世代）
// - エンドポイントはすべて POST JSON

const MAX_SNAPSHOTS = 10;
const ID_PATTERN = /^[A-Za-z0-9-]{4,64}$/;
const HASH_PATTERN = /^[a-f0-9]{64}$/;

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...CORS },
  });
}

async function getJson(env, key) {
  const raw = await env.SYNC_KV.get(key);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

const metaKey = (id) => `hh:${id}:meta`;
const currentKey = (id) => `hh:${id}:current`;
const snapKey = (id, revision) => `hh:${id}:snap:${revision}`;

async function ensureHousehold(env, id, passHash, create) {
  let meta = await getJson(env, metaKey(id));
  if (!meta) {
    if (!create) return { error: "household not found", status: 404 };
    meta = { passHash, createdAt: new Date().toISOString(), snapshots: [] };
    await env.SYNC_KV.put(metaKey(id), JSON.stringify(meta));
    return { meta };
  }
  if (meta.passHash !== passHash) return { error: "unauthorized", status: 401 };
  return { meta };
}

// 現在の状態をスナップショットへ退避してから、新しい状態で上書きする
async function storeCurrent(env, id, meta, payload, updatedAt) {
  const current = await getJson(env, currentKey(id));
  if (current) {
    await env.SYNC_KV.put(snapKey(id, current.revision), JSON.stringify(current));
    meta.snapshots = [...(meta.snapshots || []), { revision: current.revision, updated_at: current.updated_at }];
    while (meta.snapshots.length > MAX_SNAPSHOTS) {
      const dropped = meta.snapshots.shift();
      await env.SYNC_KV.delete(snapKey(id, dropped.revision));
    }
  }
  const revision = Math.max(Date.now(), (current && current.revision ? current.revision + 1 : 0));
  const next = { payload, updated_at: updatedAt || new Date().toISOString(), revision };
  await env.SYNC_KV.put(currentKey(id), JSON.stringify(next));
  await env.SYNC_KV.put(metaKey(id), JSON.stringify(meta));
  return next;
}

async function handlePost(request, env, path) {
  let body;
  try {
    body = await request.json();
  } catch {
    return json({ error: "invalid json" }, 400);
  }
  const id = String(body.id || "");
  const passHash = String(body.passHash || "");
  if (!ID_PATTERN.test(id) || !HASH_PATTERN.test(passHash)) {
    return json({ error: "invalid id or passphrase hash" }, 400);
  }

  if (path === "/register") {
    const { meta, error, status } = await ensureHousehold(env, id, passHash, true);
    if (error) return json({ error }, status);
    return json({ ok: true, createdAt: meta.createdAt });
  }

  const createOnPush = path === "/push";
  const { meta, error, status } = await ensureHousehold(env, id, passHash, createOnPush);
  if (error) return json({ error }, status);

  if (path === "/pull") {
    const current = await getJson(env, currentKey(id));
    return json({
      ok: true,
      payload: current ? current.payload : null,
      updated_at: current ? current.updated_at : null,
      revision: current ? current.revision : 0,
    });
  }

  if (path === "/push") {
    if (!body.payload || typeof body.payload !== "object") {
      return json({ error: "payload required" }, 400);
    }
    const next = await storeCurrent(env, id, meta, body.payload, body.updated_at);
    return json({ ok: true, revision: next.revision, updated_at: next.updated_at, snapshots: meta.snapshots });
  }

  if (path === "/snapshots") {
    return json({ ok: true, snapshots: [...(meta.snapshots || [])].reverse() });
  }

  if (path === "/restore") {
    const revision = Number(body.revision);
    const snap = await getJson(env, snapKey(id, revision));
    if (!snap) return json({ error: "snapshot not found" }, 404);
    const next = await storeCurrent(env, id, meta, snap.payload, snap.updated_at);
    return json({ ok: true, revision: next.revision });
  }

  if (path === "/delete") {
    await env.SYNC_KV.delete(currentKey(id));
    for (const s of meta.snapshots || []) {
      await env.SYNC_KV.delete(snapKey(id, s.revision));
    }
    await env.SYNC_KV.delete(metaKey(id));
    return json({ ok: true });
  }

  return json({ error: "unknown endpoint" }, 404);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }
    if (request.method === "GET" && url.pathname === "/") {
      return json({ app: "lost-items-sync", ok: true });
    }
    if (request.method !== "POST") {
      return json({ error: "POST only" }, 405);
    }
    try {
      return await handlePost(request, env, url.pathname);
    } catch (e) {
      return json({ error: String(e && e.message ? e.message : e) }, 500);
    }
  },
};
