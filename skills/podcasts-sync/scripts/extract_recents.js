// Apple Podcasts ホーム画面の「最近再生した項目」セクションから、
// エピソードを抽出するスクリプト（完聴・未完聴を問わず全件）。
// playwright-cli eval から IIFE として実行される（async）。
//
// 戻り値: JSON文字列
// {
//   items: [{episodeId, showId, url, title, completed}],  // 表示された全件
//   stats: {total, completed, incomplete}                  // カウント（report用）
// }
//
// 完聴判定（統計用）: lockup container 内に [data-testid="episode-duration"] が無いものを完聴とする。
// 「残り N 分」の表示要素が消えているものは Apple 側で「再生済み」扱いされている。

(async () => {
  const sections = [...document.querySelectorAll('[data-testid="section-container"]')];
  const target = sections.find(s => s.getAttribute('aria-label') === '最近再生した項目');
  if (!target) {
    return JSON.stringify({ items: [], stats: { total: 0, completed: 0, incomplete: 0 }, error: 'section not found' });
  }

  // カルーセルを最後まで送って全件ロード（最大10件）
  const rightBtn = target.querySelector('[data-testid="shelf-button-right"]');
  if (rightBtn) {
    for (let i = 0; i < 10; i++) {
      if (rightBtn.disabled) break;
      rightBtn.click();
      await new Promise(r => setTimeout(r, 600));
    }
  }

  const lockups = [...target.querySelectorAll('[data-testid="episode-shelf-lockup-container"]')];
  const items = [];
  let completed = 0;
  let incomplete = 0;

  for (const l of lockups) {
    const titleEl = l.querySelector('[data-testid="episode-lockup-title"]');
    const durEl = l.querySelector('[data-testid="episode-duration"]');
    const link = l.querySelector('a[href*="?i="]');
    if (!titleEl || !link) continue;

    if (durEl) {
      incomplete++;
    } else {
      completed++;
    }

    const u = new URL(link.href);
    const showId = u.pathname.match(/\/id(\d+)/)?.[1] ?? null;
    const episodeId = u.searchParams.get('i');
    if (!episodeId) continue;

    items.push({
      episodeId,
      showId,
      url: link.href,
      title: titleEl.textContent.trim(),
      completed: !durEl
    });
  }

  return JSON.stringify({
    items,
    stats: { total: lockups.length, completed, incomplete }
  });
})()
