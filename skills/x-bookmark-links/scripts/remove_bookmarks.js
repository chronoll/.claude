// 現在表示中の X 投稿ページで bookmark 済みなら解除する。
// navigation 自体は Python wrapper 側で行う。
//
// 設定は globalThis 経由で注入する:
// - __X_BOOKMARK_REMOVE_TARGET__: { postUrl, statusId, authorHandle } | undefined
// - __X_BOOKMARK_REMOVE_WAIT_MS__: number | undefined
//
// 戻り値: JSON文字列
// {
//   postUrl,
//   statusId,
//   status,
//   detail,
//   page: { title, url }
// }

(async () => {
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

  const waitMs = Number(globalThis.__X_BOOKMARK_REMOVE_WAIT_MS__) > 0
    ? Math.floor(Number(globalThis.__X_BOOKMARK_REMOVE_WAIT_MS__))
    : 700;
  const target = globalThis.__X_BOOKMARK_REMOVE_TARGET__;

  if (!target || typeof target.postUrl !== 'string' || !target.postUrl.trim()) {
    return JSON.stringify({
      status: 'error',
      detail: 'missing_target',
      page: { title: document.title, url: window.location.href }
    });
  }

  const statusId = typeof target.statusId === 'string' && target.statusId ? target.statusId : null;
  const expectedPath = statusId ? `/status/${statusId}` : null;

  const isLoginPage = () => {
    const path = window.location.pathname || '';
    if (path.startsWith('/i/flow/login') || path === '/login') return true;
    const text = document.body?.innerText ?? '';
    return /sign in|log in|ログイン|ログインして/i.test(text);
  };

  if (isLoginPage()) {
    return JSON.stringify({
      postUrl: target.postUrl,
      statusId,
      status: 'error',
      detail: 'login_required',
      page: { title: document.title, url: window.location.href }
    });
  }

  if (expectedPath && !window.location.pathname.includes(expectedPath)) {
    return JSON.stringify({
      postUrl: target.postUrl,
      statusId,
      status: 'error',
      detail: 'unexpected_page',
      page: { title: document.title, url: window.location.href }
    });
  }

  const articleForStatusId = value => {
    if (!value) return document.querySelector('article[data-testid="tweet"]');
    const anchors = [...document.querySelectorAll(`a[href*="/status/${value}"]`)];
    for (const anchor of anchors) {
      const article = anchor.closest('article[data-testid="tweet"]');
      if (article) return article;
    }
    return document.querySelector('article[data-testid="tweet"]');
  };

  const bookmarkStateForArticle = article => {
    if (!article) return { status: 'article-missing', button: null };

    const removeButton = article.querySelector('[data-testid="removeBookmark"]');
    if (removeButton) return { status: 'bookmarked', button: removeButton };

    const addButton = article.querySelector('[data-testid="bookmark"]');
    if (addButton) return { status: 'not-bookmarked', button: addButton };

    return { status: 'button-missing', button: null };
  };

  let article = null;
  let bookmarkState = { status: 'article-missing', button: null };

  for (let i = 0; i < 12; i++) {
    article = articleForStatusId(statusId);
    bookmarkState = bookmarkStateForArticle(article);
    if (bookmarkState.status === 'bookmarked' || bookmarkState.status === 'not-bookmarked') break;
    await sleep(250);
  }

  if (bookmarkState.status === 'not-bookmarked') {
    return JSON.stringify({
      postUrl: target.postUrl,
      statusId,
      status: 'already-removed',
      detail: 'bookmark button already in add state',
      page: { title: document.title, url: window.location.href }
    });
  }

  if (bookmarkState.status !== 'bookmarked' || !bookmarkState.button) {
    return JSON.stringify({
      postUrl: target.postUrl,
      statusId,
      status: 'error',
      detail: bookmarkState.status,
      page: { title: document.title, url: window.location.href }
    });
  }

  bookmarkState.button.click();
  await sleep(waitMs);

  for (let i = 0; i < 8; i++) {
    article = articleForStatusId(statusId);
    bookmarkState = bookmarkStateForArticle(article);
    if (bookmarkState.status === 'not-bookmarked') {
      return JSON.stringify({
        postUrl: target.postUrl,
        statusId,
        status: 'removed',
        detail: 'removeBookmark clicked',
        page: { title: document.title, url: window.location.href }
      });
    }
    await sleep(waitMs);
  }

  return JSON.stringify({
    postUrl: target.postUrl,
    statusId,
    status: 'error',
    detail: 'bookmark state did not change after click',
    page: { title: document.title, url: window.location.href }
  });
})()
