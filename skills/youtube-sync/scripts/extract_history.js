// YouTube再生履歴ページから対象日に視聴した動画を抽出するスクリプト。
// playwright-cli eval から IIFE として実行される。
// 使用時に __TARGET_DATES_JSON__ を `["2026-05-04", "2026-05-03"]` のようなJSON文字列に置換すること。
// Shorts動画は除外する。

(() => {
  const targetDates = new Set(__TARGET_DATES_JSON__);

  const now = new Date();
  const isoOf = (d) => {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const dd = String(d.getDate()).padStart(2, '0');
    return `${y}-${m}-${dd}`;
  };
  const todayISO = isoOf(now);

  const dayMap = { '日曜日': 0, '月曜日': 1, '火曜日': 2, '水曜日': 3, '木曜日': 4, '金曜日': 5, '土曜日': 6 };

  const normalizeHeader = (txt) => {
    if (!txt) return null;
    const t = txt.trim();
    if (t === '今日' || t === 'Today') return todayISO;
    if (t === '昨日' || t === 'Yesterday') {
      const d = new Date(now); d.setDate(d.getDate() - 1); return isoOf(d);
    }
    if (Object.prototype.hasOwnProperty.call(dayMap, t)) {
      const targetDow = dayMap[t];
      const todayDow = now.getDay();
      let diff = todayDow - targetDow;
      if (diff <= 0) diff += 7;
      const d = new Date(now); d.setDate(d.getDate() - diff); return isoOf(d);
    }
    const m = t.match(/^(\d+)月(\d+)日$/);
    if (m) {
      const month = parseInt(m[1], 10);
      const day = parseInt(m[2], 10);
      const candidate = new Date(now.getFullYear(), month - 1, day);
      if (candidate > now) candidate.setFullYear(candidate.getFullYear() - 1);
      return isoOf(candidate);
    }
    const isoMatch = t.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (isoMatch) return t;
    return null;
  };

  const sections = document.querySelectorAll('ytd-item-section-renderer');
  const watched = new Map();
  const sectionStats = [];

  for (const sec of sections) {
    const headerEl = sec.querySelector('#title');
    const headerText = headerEl ? headerEl.textContent.trim() : '';
    const sectionDate = normalizeHeader(headerText);
    sectionStats.push({ header: headerText, normalized: sectionDate, matched: sectionDate ? targetDates.has(sectionDate) : false });
    if (!sectionDate || !targetDates.has(sectionDate)) continue;

    const links = sec.querySelectorAll('a[href*="/watch"], a[href*="/shorts/"]');
    for (const a of links) {
      let url;
      try { url = new URL(a.href); } catch { continue; }
      let id = null;
      let type = null;
      if (url.pathname === '/watch') {
        id = url.searchParams.get('v');
        type = 'watch';
      } else if (url.pathname.startsWith('/shorts/')) {
        id = url.pathname.split('/')[2];
        type = 'shorts';
      }
      if (!id) continue;
      if (type === 'shorts') continue;

      const text = a.textContent.trim();
      const isTimestamp = /^\d{1,2}:\d{2}(:\d{2})?$/.test(text);

      if (!watched.has(id)) {
        watched.set(id, {
          id,
          url: `https://www.youtube.com/watch?v=${id}`,
          title: '',
          watchedDate: sectionDate
        });
      }
      const entry = watched.get(id);
      if (!isTimestamp && text && !entry.title) entry.title = text;
    }
  }

  return JSON.stringify({
    videos: [...watched.values()],
    sections: sectionStats,
    targetDates: [...targetDates]
  });
})()
