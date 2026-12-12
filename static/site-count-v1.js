/* Saved You a Seat Studios · anonymous, site-scoped daily totals, version 1.
   This file is distributed unchanged from the Studio repository. */
(() => {
  'use strict';
  const name = document.currentScript?.getAttribute('data-syas-site');
  if (!name || window.top !== window.self || window.__syasCountInstalled ||
      navigator.globalPrivacyControl || navigator.doNotTrack === '1' ||
      !window.crypto?.randomUUID || !window.fetch || location.protocol !== 'https:') return;
  window.__syasCountInstalled = true;
  function optedOut() {
    if (navigator.globalPrivacyControl || navigator.doNotTrack==='1') return true;
    if (name!=='oracle-site') return false;
    try { return localStorage.getItem('oracle_analytics_opt_out')==='1'; }
    catch { return true; }
  }
  if (optedOut()) return;
  const endpoint = 'https://savedyouaseatstudios.com/api/site-count';
  const apps = {'wpc':'wpc-dashboard','hive':'hive-app','jjs':'jjs-app'};
  const rooms = ['sun','syas','tne','itp','pvine','lovers','burn','natwrites','ldl'];
  const labels = {
    '':'home',index:'home',artist:'about',about:'about',approach:'about',overview:'about',
    contact:'contact',work:'work',projects:'work',technology:'services',services:'services',
    meet:'book',book:'book',booking:'book',privacy:'privacy',shop:'shop',browse:'shop',store:'shop',
    books:'stories',stories:'stories',demos:'demo',workbench:'demo',office:'office',
    gallery:'gallery',custom:'custom',salon:'home',garden:'home',guide:'about',
  };
  const at = (host,domain) => host===domain || host.endsWith('.'+domain);
  function referrer() {
    if (!document.referrer) return 'direct';
    try {
      const h=new URL(document.referrer).hostname;
      if (h===location.hostname) return 'internal';
      if (at(h,'savedyouaseatstudios.com')) return 'studio';
      if (/(^|\.)google\.[a-z.]{2,7}$/.test(h)) return 'google';
      for (const brand of ['bing','instagram','facebook','linkedin','youtube','pinterest','tiktok']) {
        if (at(h,brand+'.com')) return brand;
      }
      return 'other';
    } catch { return 'direct'; }
  }
  const time=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Los_Angeles',year:'numeric',month:'2-digit',day:'2-digit'});
  // Store a calendar day locally per site. Never store or send a browser ID.
  function visitGap(site) {
    try {
      const parts=Object.fromEntries(time.formatToParts(new Date()).map(x=>[x.type,x.value]));
      const today=Date.UTC(+parts.year,+parts.month-1,+parts.day)/86400000;
      const key='syas.day.'+site;
      const previous=Number(localStorage.getItem(key));
      if (previous!==today) localStorage.setItem(key,String(today));
      return Number.isInteger(previous) && previous>0 && previous<=today ? Math.min(15,today-previous) : 15;
    } catch { return -1; }
  }
  let site, page, source, last='';
  function count(kind) {
    if (optedOut()) return;
    const data = {site,kind,page,source,gap:kind==='view'?visitGap(site):0,operationId:crypto.randomUUID()};
    // Same one-use operation ID on retry. The host page never waits on metrics.
    const send=()=>fetch(endpoint,{method:'POST',mode:'cors',credentials:'omit',referrerPolicy:'no-referrer',
      keepalive:true,cache:'no-store',redirect:'error',body:JSON.stringify(data)});
    send().catch(()=>{ if (navigator.onLine) send().catch(()=>undefined); });
  }
  function read() {
    if (document.prerendering) return;
    let id=name, label;
    const path=location.pathname.toLowerCase().replace(/^\/+|\/+$/g,'');
    if (name==='studio') {
      const slug=document.querySelector('[data-planet-visit]')?.getAttribute('data-planet-visit');
      if (!slug || slug!==path) return;
      if (Object.hasOwn(apps,slug)) id=apps[slug];
      else if (rooms.includes(slug)) id='desk-'+slug;
      else return;
      label=slug==='hive'?'members':slug==='jjs'?'classroom':'workspace';
    } else if (name==='hive-app' || name==='jjs-app') {
      if (name==='jjs-app' && !['','login'].includes(path)) return;
      if (/^(oauth|auth|api|reset|invite)(\/|$)/.test(path)) return;
      label=name==='hive-app'?'members':'classroom';
    } else {
      if (/^(api|admin|auth|login|sign-in|signin|oauth|account|guest|email|reset|invite|settings|studio|private|404)(\/|\.|$)/.test(path)) { page=null; last=''; return; }
      // Public-facing entry points only. Never count organizer results, family
      // portals, private notes or guest authorization screens as public pages.
      if (/^(results|register|request-access|invitation|parents?|family|portal|journal)(\/|\.|$)/.test(path)) { page=null; last=''; return; }
      if (name==='nellie-site' && path && !/^privacy\/?$/.test(path)) { page=null; last=''; return; }
      const key=path.endsWith('privacy.html')?'privacy':path.split('/')[0].replace(/\.html$/,'');
      label=Object.hasOwn(labels,key)?labels[key]:'other';
    }
    if (last===id+':'+label) return;
    site=id; page=label; source=last?'internal':referrer(); last=id+':'+label;
    count('view');
  }
  if (name==='studio') window.addEventListener('studio:workspace',read);
  else if (!['jjs-app','hive-app'].includes(name)) {
    window.navigation?.addEventListener('currententrychange',read);
    window.addEventListener('popstate',read);
    document.addEventListener('click',e=>{
      if (!page || !e.isTrusted || e.button!==0) return;
      const a=e.target.closest?.('a[href],button,[data-contact-open],[data-syas-action],[data-studio-action]');
      if (!a) return;
      const action=a.getAttribute('data-syas-action') || a.getAttribute('data-studio-action');
      if (['book','contact','shop','signup','email','call','portfolio'].includes(action)) return count(action);
      if (a.hasAttribute('data-contact-open') || a.hasAttribute('data-build-start')) return count('contact');
      if (!a.href || typeof a.href !== 'string') return;
      let link;
      try { link=new URL(a.href); } catch { return; }
      if (link.protocol==='mailto:') return count('email');
      if (link.protocol==='tel:') return count('call');
      if (!['https:','http:'].includes(link.protocol)) return;
      const h=link.hostname,p=(link.pathname+link.hash).toLowerCase();
      if (at(h,'calendar.app.google') || at(h,'calendar.google.com') || at(h,'calendly.com') ||
          at(h,'vagaro.com') || /[/#](book|appointment|schedule|meet)(ing)?([.\/-]|$)/.test(p)) return count('book');
      if (at(h,'etsy.com') || /[/#](shop|store|checkout)([.\/-]|$)/.test(p)) return count('shop');
      if (/[/#](contact|inquiry|inquire|talk)([.\/-]|$)/.test(p)) return count('contact');
      if (/[/#](join|signup|sign-up|register|request-access)([.\/-]|$)/.test(p)) return count('signup');
    },true);
    document.addEventListener('submit',e=>{
      if (page && e.isTrusted && e.target.matches('form[data-contact-form],form#contact-form,form[data-syas-inquiry]')) count('inquiry');
    },true);
  }
  document.addEventListener('prerenderingchange',read,{once:true});
  read();
})();
