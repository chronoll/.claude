// X のブックマークページから投稿と外部リンクを抽出する。
// playwright-cli eval から IIFE として実行される（async）。
//
// 設定は globalThis 経由で注入する:
// - __X_BOOKMARK_LIMIT__: number | undefined
// - __X_BOOKMARK_UNTIL_STATUS_ID__: string | undefined
// - __X_BOOKMARK_POST_DATE_SINCE__: ISO datetime string | undefined
// - __X_BOOKMARK_MAX_SCROLL_ROUNDS__: number | undefined
// - __X_BOOKMARK_IDLE_ROUNDS__: number | undefined
//
// 戻り値: JSON文字列
// {
//   page: { title, url },
//   posts: [{
//     index,
//     statusId,
//     authorHandle,
//     postUrl,
//     postedAt,
//     text,
//     primaryExternalLink,
//     externalLinks
//   }],
//   stats: { requested, found, withExternalLinks },
//   scan: { ... }
// }

(async () => {
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

  const toPositiveInt = value => {
    const num = Number(value);
    return Number.isFinite(num) && num > 0 ? Math.floor(num) : null;
  };

  const parseIsoTime = value => {
    if (typeof value !== 'string' || !value.trim()) return null;
    const timestamp = Date.parse(value);
    return Number.isFinite(timestamp) ? timestamp : null;
  };

  const requestedLimit = toPositiveInt(globalThis.__X_BOOKMARK_LIMIT__);
  const untilStatusId =
    typeof globalThis.__X_BOOKMARK_UNTIL_STATUS_ID__ === 'string' &&
    globalThis.__X_BOOKMARK_UNTIL_STATUS_ID__.trim()
      ? globalThis.__X_BOOKMARK_UNTIL_STATUS_ID__.trim()
      : null;
  const postDateSince = parseIsoTime(globalThis.__X_BOOKMARK_POST_DATE_SINCE__);
  const maxScrollRounds = toPositiveInt(globalThis.__X_BOOKMARK_MAX_SCROLL_ROUNDS__) ?? 120;
  const idleRounds = toPositiveInt(globalThis.__X_BOOKMARK_IDLE_ROUNDS__) ?? 3;

  const bodyText = () => document.body?.innerText ?? '';

  const normalizeUrl = value => {
    try {
      return new URL(value, window.location.href).toString();
    } catch {
      return null;
    }
  };

  const statusInfoFromHref = href => {
    const normalized = normalizeUrl(href);
    if (!normalized) return null;
    try {
      const url = new URL(normalized);
      const match = url.pathname.match(/^\/([^/]+)\/status\/(\d+)/);
      if (!match) return null;
      return {
        authorHandle: match[1],
        statusId: match[2],
        postUrl: `https://x.com/${match[1]}/status/${match[2]}`
      };
    } catch {
      return null;
    }
  };

  const hostType = href => {
    try {
      const host = new URL(href).hostname.replace(/^www\./, '');
      if (host === 't.co') return 'tco';
      if (host === 'x.com' || host === 'twitter.com' || host.endsWith('.x.com') || host.endsWith('.twitter.com')) {
        return 'x';
      }
      return 'external';
    } catch {
      return 'unknown';
    }
  };

  const looksLikeAbsoluteUrl = value => /^https?:\/\//i.test(value);
  const looksLikeDomainText = value => /^[a-z0-9.-]+\.[a-z]{2,}(?:\/\S*)?$/i.test(value);

  const normalizeCandidateUrl = value => {
    if (!value) return null;
    const trimmed = value.trim();
    if (!trimmed) return null;
    if (looksLikeAbsoluteUrl(trimmed)) return trimmed;
    if (looksLikeDomainText(trimmed)) return `https://${trimmed}`;
    return null;
  };

  const normalizeTruncatedUrlText = value => {
    if (!value) return null;
    const trimmed = value.trim();
    if (!/^https?:\/\//i.test(trimmed) && !looksLikeDomainText(trimmed)) return null;
    const compact = value
      .replace(/\s+/g, '')
      .replace(/\u2026+$/u, '')
      .replace(/\.{3,}$/g, '');
    return normalizeCandidateUrl(compact);
  };

  const extractExternalLinksFromText = textSource => {
    const lines = textSource
      .split('\n')
      .map(line => line.trim())
      .filter(Boolean);
    const links = [];
    const seen = new Set();
    const fragmentPattern = /^[A-Za-z0-9._~:/?#[\]@!$&'()*+,;=%-]+(?:…)?$/u;

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      let rawCandidate = null;

      if (/^https?:\/\/$/i.test(line) || /^https?:\/\/\S+$/i.test(line)) {
        const parts = [line];
        let j = i + 1;

        while (j < lines.length && parts.length < 5) {
          const next = lines[j];
          if (!fragmentPattern.test(next)) break;
          parts.push(next);
          if (next.endsWith('…')) break;
          j += 1;
        }

        rawCandidate = parts.join('');
        i += parts.length - 1;
      }

      const normalized = normalizeTruncatedUrlText(rawCandidate);
      if (!normalized) continue;
      if (hostType(normalized) !== 'external') continue;
      if (seen.has(normalized)) continue;

      seen.add(normalized);
      links.push(normalized);
    }

    return links;
  };

  const extractExpandedExternalUrl = anchor => {
    const href = normalizeUrl(anchor.getAttribute('href') || anchor.href);
    if (!href) return null;

    const hrefType = hostType(href);
    if (hrefType === 'external') return href;
    if (hrefType === 'x') return null;

    const candidates = [
      anchor.getAttribute('title'),
      anchor.title,
      anchor.getAttribute('aria-label'),
      anchor.textContent,
      anchor.innerText
    ];

    for (const candidate of candidates) {
      const normalized = normalizeTruncatedUrlText(candidate) || normalizeCandidateUrl(candidate);
      if (normalized && hostType(normalized) === 'external') return normalized;
    }

    return href;
  };

  const getTweetText = article => {
    const nodes = [...article.querySelectorAll('[data-testid="tweetText"]')];
    const parts = nodes.map(node => node.innerText.trim()).filter(Boolean);
    return parts.length ? parts.join('\n') : null;
  };

  const getPostedAt = article => article.querySelector('time')?.getAttribute('datetime') ?? null;

  const collectExternalLinks = (article, canonicalPostUrl) => {
    const links = [];
    const seen = new Set();
    const anchors = [...article.querySelectorAll('a[href]')];

    for (const anchor of anchors) {
      const href = normalizeUrl(anchor.getAttribute('href') || anchor.href);
      if (!href) continue;
      if (canonicalPostUrl && href === canonicalPostUrl) continue;

      const candidate = extractExpandedExternalUrl(anchor);
      if (!candidate) continue;

      const normalized = normalizeUrl(candidate);
      if (!normalized) continue;
      if (hostType(normalized) !== 'external' && hostType(normalized) !== 'tco') continue;
      if (seen.has(normalized)) continue;

      seen.add(normalized);
      links.push(normalized);
    }

    if (links.length === 0) {
      const textSource = article.innerText ?? '';
      for (const normalized of extractExternalLinksFromText(textSource)) {
        if (seen.has(normalized)) continue;
        seen.add(normalized);
        links.push(normalized);
      }
    }

    const hasExpandedExternal = links.some(link => hostType(link) === 'external');
    if (hasExpandedExternal) {
      return links.filter(link => hostType(link) !== 'tco');
    }

    return links;
  };

  const isLoginWall = () => {
    const path = window.location.pathname;
    if (path === '/login' || path.startsWith('/i/flow/login')) return true;
    const text = bodyText();
    return /ログイン|Sign in|Sign up/i.test(text) && !document.querySelector('article[data-testid="tweet"]');
  };

  const resetToTop = async () => {
    for (let i = 0; i < 4; i++) {
      window.scrollTo(0, 0);
      document.scrollingElement?.scrollTo?.(0, 0);
      await sleep(400);
    }
  };

  const extractPost = article => {
    const anchors = [...article.querySelectorAll('a[href]')];
    const statusInfos = anchors
      .map(anchor => statusInfoFromHref(anchor.getAttribute('href') || anchor.href))
      .filter(Boolean);

    if (!statusInfos.length) return null;

    const canonical = statusInfos[0];
    const externalLinks = collectExternalLinks(article, canonical.postUrl);

    return {
      statusId: canonical.statusId,
      authorHandle: canonical.authorHandle,
      postUrl: canonical.postUrl,
      postedAt: getPostedAt(article),
      text: getTweetText(article),
      primaryExternalLink: externalLinks[0] ?? null,
      externalLinks
    };
  };

  const collectedByStatusId = new Map();
  const statusOrder = [];

  const captureVisiblePosts = () => {
    let added = 0;
    const articles = [...document.querySelectorAll('article[data-testid="tweet"]')];

    for (const article of articles) {
      const post = extractPost(article);
      if (!post || collectedByStatusId.has(post.statusId)) continue;
      collectedByStatusId.set(post.statusId, post);
      statusOrder.push(post.statusId);
      added += 1;
    }

    return added;
  };

  const snapshotPosts = () =>
    statusOrder
      .map(statusId => collectedByStatusId.get(statusId))
      .filter(Boolean);

  const postsContainBoundary = posts => (untilStatusId ? posts.some(post => post.statusId === untilStatusId) : false);
  const postsCrossPostDateBoundary = posts =>
    Boolean(
      postDateSince &&
        posts.some(post => {
          const timestamp = parseIsoTime(post.postedAt);
          return Number.isFinite(timestamp) && timestamp < postDateSince;
        })
    );

  const buildReturnedPosts = () => {
    let posts = snapshotPosts();
    let boundaryFound = false;

    if (untilStatusId) {
      const boundaryIndex = posts.findIndex(post => post.statusId === untilStatusId);
      if (boundaryIndex >= 0) {
        boundaryFound = true;
        posts = posts.slice(0, boundaryIndex);
      }
    }

    if (postDateSince) {
      posts = posts.filter(post => {
        const timestamp = parseIsoTime(post.postedAt);
        return !Number.isFinite(timestamp) || timestamp >= postDateSince;
      });
    }

    if (requestedLimit) {
      posts = posts.slice(0, requestedLimit);
    }

    return { posts, boundaryFound };
  };

  await resetToTop();

  if (isLoginWall()) {
    return JSON.stringify({
      page: { title: document.title, url: window.location.href },
      posts: [],
      stats: { requested: requestedLimit, found: 0, withExternalLinks: 0 },
      scan: {
        mode: untilStatusId ? 'until-status-id' : postDateSince ? 'post-date-since' : requestedLimit ? 'limit' : 'full',
        stop_reason: 'login_required',
        scroll_rounds: 0,
        max_scroll_rounds: maxScrollRounds,
        idle_rounds: idleRounds,
        until_status_id: untilStatusId,
        until_status_found: false,
        post_date_since: postDateSince ? new Date(postDateSince).toISOString() : null
      },
      error: 'login_required'
    });
  }

  let stopReason = 'max_scroll_rounds';
  let scrollRounds = 0;
  let stagnantRounds = 0;
  let previousHeight = document.body.scrollHeight;

  captureVisiblePosts();

  for (; scrollRounds < maxScrollRounds; scrollRounds += 1) {
    const seenPosts = snapshotPosts();

    if (requestedLimit && seenPosts.length >= requestedLimit) {
      stopReason = 'limit_reached';
      break;
    }

    if (postsContainBoundary(seenPosts)) {
      stopReason = 'cursor_reached';
      break;
    }

    if (postsCrossPostDateBoundary(seenPosts)) {
      stopReason = 'post_date_boundary_reached';
      break;
    }

    const previousScrollY = window.scrollY;
    const step = Math.max(Math.floor(window.innerHeight * 0.9), 700);
    window.scrollBy(0, step);
    if (window.scrollY === previousScrollY) {
      window.scrollTo(0, document.body.scrollHeight);
    }

    await sleep(900);

    const added = captureVisiblePosts();
    const nextHeight = document.body.scrollHeight;
    const scrollDidNotMove = window.scrollY === previousScrollY;

    if (added === 0 && nextHeight === previousHeight && scrollDidNotMove) {
      stagnantRounds += 1;
    } else {
      stagnantRounds = 0;
    }

    previousHeight = nextHeight;

    if (stagnantRounds >= idleRounds) {
      stopReason = 'end_of_timeline';
      break;
    }
  }

  const seenPosts = snapshotPosts();
  const { posts: filteredPosts, boundaryFound } = buildReturnedPosts();
  const posts = filteredPosts.map((post, index) => ({
    index: index + 1,
    ...post
  }));

  return JSON.stringify({
    page: { title: document.title, url: window.location.href },
    posts,
    stats: {
      requested: requestedLimit,
      found: posts.length,
      withExternalLinks: posts.filter(post => post.externalLinks.length > 0).length
    },
    scan: {
      mode: untilStatusId ? 'until-status-id' : postDateSince ? 'post-date-since' : requestedLimit ? 'limit' : 'full',
      stop_reason: stopReason,
      scroll_rounds: scrollRounds,
      max_scroll_rounds: maxScrollRounds,
      idle_rounds: idleRounds,
      until_status_id: untilStatusId,
      until_status_found: boundaryFound,
      post_date_since: postDateSince ? new Date(postDateSince).toISOString() : null,
      seen_posts: seenPosts.length,
      returned_posts: posts.length,
      newest_seen_status_id: seenPosts[0]?.statusId ?? null,
      oldest_seen_status_id: seenPosts[seenPosts.length - 1]?.statusId ?? null,
      newest_returned_status_id: posts[0]?.statusId ?? null,
      oldest_returned_status_id: posts[posts.length - 1]?.statusId ?? null
    }
  });
})()
