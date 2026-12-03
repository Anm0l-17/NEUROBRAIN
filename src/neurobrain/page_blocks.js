// Runs in the Brave tab: the highlighted text, or else the page's text blocks for Python to filter.
(function () {
  var picked = String(window.getSelection()).trim();
  if (picked) return JSON.stringify({ selection: picked });
  // Google Sheets draws its cells as a picture: ask this sheet for its own rows instead.
  var sheet = location.href.match(/^https:\/\/docs\.google\.com\/spreadsheets\/(?:u\/\d+\/)?d\/([\w-]+)/);
  if (sheet) {
    var tab = (location.href.match(/[#&?]gid=(\d+)/) || [])[1];
    var ask = new XMLHttpRequest();
    ask.open('GET', '/spreadsheets/d/' + sheet[1] + '/gviz/tq?tqx=out:csv&headers=1' + (tab ? '&gid=' + tab : ''), false);
    ask.send();
    return JSON.stringify({ sheet: ask.status === 200 ? ask.responseText : '' });
  }
  var chrome = 'nav,header,footer,aside,figure,table,dialog,[role=navigation],[role=banner],' +
    '[role=contentinfo],[role=complementary],[role=dialog],[aria-hidden=true],' +
    // Video sites: the bar on top, the side list, other videos and the comments.
    'ytd-masthead,ytd-comments,#comments,#secondary,#related';
  // A class or id word that names a side box ("comments-list"), not a page setting ("has-sidebar").
  var junk = /(^| )(comments?|sidebar|menu|navbox|footer|promo|related|share|social|cookie|banner|advert|ads?|subscribe|newsletter|reflist|references|infobox|toc|hatnote|caption)($|[-_ ])/i;
  var total = document.querySelectorAll('p').length;
  var main = 'article,main,[role=main]';
  var blocks = [];
  function side(e) {
    if (e.closest(chrome) || !e.getClientRects().length) return true;
    for (var n = e; n && n !== document.body && !n.matches(main); n = n.parentElement) {
      // A wrapper holding most of the paragraphs is the page itself, whatever it is called.
      if (junk.test((n.id || '') + ' ' + (n.getAttribute('class') || '')) && n.querySelectorAll('p').length * 2 <= total) return true;
    }
    return false;
  }
  function block(e) {
    var linked = 0;
    e.querySelectorAll('a').forEach(function (a) { linked += a.innerText.length; });
    return { text: e.innerText.trim(), linked: linked, main: !!e.closest(main) };
  }
  document.querySelectorAll('p,li,blockquote').forEach(function (e) {
    if (!e.querySelector('p,li') && !side(e) && e.innerText.trim()) blocks.push(block(e));
  });
  // Pages built without paragraphs: every box that holds text of its own, for when the above finds nothing.
  var other = [], boxes = new Set(), walker = document.createTreeWalker(document.body, 4), node;
  while ((node = walker.nextNode()) && boxes.size < 1500) {
    var e = node.parentElement;
    if (!e || !node.nodeValue.trim() || e.closest('script,style,noscript,textarea,select,button')) continue;
    while (e.parentElement && /^(inline|contents)/.test(getComputedStyle(e).display)) e = e.parentElement;
    if (e !== document.body) boxes.add(e);
  }
  boxes.forEach(function (e) { if (!side(e)) other.push(block(e)); });
  return JSON.stringify({ blocks: blocks, other: other });
})()
