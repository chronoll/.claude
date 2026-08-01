// note.com の「スキした記事」一覧から最大10件をAPI経由で取得するスクリプト。
// playwright-cli eval から IIFE として実行される（async）。
// ブラウザのログイン Cookie を使って同origin fetch するため、ログイン済みブラウザ前提。
//
// 戻り値: JSON文字列
// {
//   items: [{key, title, url, author}],
//   stats: {total}
// }
//
// 補足: note.com Web/APIどちらも `/notes/liked` は最新10件のみ返す（ページネーション不可）。
// 毎回呼んで蓄積する運用前提。

(async () => {
  const r = await fetch('/api/v1/notes/liked?note_intro_only=true&page=1', {
    credentials: 'include',
    headers: { Accept: 'application/json' }
  });
  if (!r.ok) {
    return JSON.stringify({ items: [], stats: { total: 0 }, error: `API status ${r.status}` });
  }
  const j = await r.json();
  const notes = j?.data?.notes ?? [];
  const items = notes.map(n => ({
    key: n.key,
    title: n.name,
    url: n.note_url,
    author: n.user?.nickname ?? n.user?.urlname ?? null
  })).filter(x => x.key && x.url);

  return JSON.stringify({
    items,
    stats: { total: items.length }
  });
})()
