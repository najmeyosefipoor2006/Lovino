(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const apiBase = $('app').dataset.api;
  const urls = $('app').dataset;
  const state = {conversation: null, conversations: [], busy: false, pending: null, hasEarlier: false, before: null, more: false};
  const labels = {city:'شهر',guest_count:'مهمان',budget:'بودجه',style:'سبک',wedding_date:'تاریخ مراسم',require_parking:'پارکینگ',require_open_space:'فضای باز'};
  const categoryLabels = {hall:'تالار',salon:'آرایش',photo:'عکاسی',dress:'لباس',decor:'گل‌آرایی',music:'موسیقی',transport:'ماشین',cake:'کیک',invitations:'دعوت‌نامه'};
  const faNumber = value => new Intl.NumberFormat('fa-IR').format(value);
  const money = value => `${faNumber(value)} تومان`;
  const csrf = () => document.querySelector('[name=csrfmiddlewaretoken]').value;
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const button = (text, className, action) => {
    const node = element('button', className, text);
    node.type = 'button'; node.addEventListener('click', action); return node;
  };
  function showError(message) {
    $('errorBanner').replaceChildren(element('span','',message), button('×','icon-button',() => $('errorBanner').hidden = true));
    $('errorBanner').hidden = false;
  }
  function announce(text) {$('chatAnnouncement').textContent = text; $('chatAnnouncement').hidden = false; setTimeout(() => $('chatAnnouncement').hidden = true,6000);}
  async function api(path, method = 'GET', body) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 155000);
    try {
      const response = await fetch(path, {method, credentials:'same-origin', signal:controller.signal, headers:{'Content-Type':'application/json','X-CSRFToken':csrf()}, ...(body ? {body:JSON.stringify(body)} : {})});
      let data;
      try { data = await response.json(); } catch { throw new Error('پاسخ سرور معتبر نیست؛ صفحه رو تازه کن و دوباره تلاش کن.'); }
      if (!response.ok) throw new Error(data.error || (response.status === 404 ? 'این گفتگو پیدا نشد یا در دسترس حساب شما نیست.' : 'در دریافت پاسخ مشکلی پیش اومد.'));
      return data;
    } finally { clearTimeout(timer); }
  }
  function setBusy(value) {
    state.busy = value;
    $('sendButton').disabled = value;
    $('newChat').disabled = value;
    $('deleteChat').disabled = value;
    $('forgetMemory').disabled = value;
    $('renameChat').disabled = value;
    $('thinking').hidden = !value;
    $('messageForm').setAttribute('aria-busy', String(value));
  }
  function scrollBottom() { $('chatArea').scrollTop = $('chatArea').scrollHeight; }
  function showSidebar(open) {
    $('sidebar').classList.toggle('open',open);
    $('sidebarOverlay').hidden = !open;
    $('sidebarToggle').setAttribute('aria-expanded',String(open));
  }
  function renderFacts(facts = {}) {
    const panel = $('factsPanel'); panel.replaceChildren();
    let count = 0;
    Object.entries(labels).forEach(([key,label]) => {
      if (facts[key] === undefined || facts[key] === null || facts[key] === '') return;
      const value = typeof facts[key] === 'boolean' ? (facts[key] ? 'ضروری' : 'الزامی نیست') : key === 'budget' ? money(facts[key]) : key === 'guest_count' ? `${faNumber(facts[key])} نفر` : facts[key];
      const row = element('div','fact-row'); row.append(element('span','',label),element('span','fact-value',value)); panel.append(row); count++;
    });
    for (const [key,label] of [['priorities','اولویت بالاتر'],['low_priorities','اولویت کمتر'],['excluded_categories','حذف‌شده']]) {
      if (facts[key]?.length) { panel.append(element('p','fact-notes',`${label}: ${facts[key].map(key => categoryLabels[key] || key).join('، ')}`)); count++; }
    }
    if (facts.notes?.length) {
      const details = element('details','fact-notes'); details.append(element('summary','',`یادداشت‌ها (${faNumber(facts.notes.length)})`));
      facts.notes.forEach(note => details.append(element('p','',note))); panel.append(details); count++;
    }
    if (facts.category_limits) Object.entries(facts.category_limits).forEach(([key, amount]) => {panel.append(element('p','fact-notes',`سقف ${categoryLabels[key] || key}: ${money(amount)}`)); count++;});
    if (!count) panel.append(element('p','','هر چیزی درباره مراسمت بگی، اینجا یادم می‌مونه.'));
    $('forgetMemory').hidden = !count;
  }
  function renderConversationList() {
    const list = $('conversationList'); list.replaceChildren();
    if (!state.conversations.length) list.append(element('p','sidebar-empty','اولین گفتگوی شما از همین‌جا شروع می‌شه.'));
    state.conversations.forEach(conversation => {
      const node = button(conversation.title,'conversation-item',() => {if (!state.busy) openConversation(conversation.id).catch(error => showError(error.message));});
      node.title = conversation.title;
      if (state.conversation?.id === conversation.id) { node.classList.add('active'); node.setAttribute('aria-current','page'); }
      list.append(node);
    });
    $('conversationCount').textContent = state.conversations.length ? faNumber(state.conversations.length) : '';
    $('moreConversations').hidden = !state.more;
  }
  async function refreshList(append = false) {
    const query = new URLSearchParams({offset:append ? state.conversations.length : 0, q:$('conversationSearch').value.trim()});
    const data = await api(apiBase + '?' + query);
    state.conversations = append ? state.conversations.concat(data.conversations) : data.conversations;
    state.more = data.has_more;
    if (!state.conversation) renderFacts(data.memory);
    renderConversationList(); return data;
  }
  function updateConversation(conversation) {
    state.conversation = conversation;
    renderFacts(conversation.facts);
    $('chatTitle').textContent = conversation.title;
    for (const id of ['renameChat','exportChat','deleteChat']) $(id).hidden = false;
    history.replaceState(null,'',`#${conversation.id}`);
    const old = state.conversations.findIndex(row => row.id === conversation.id);
    if (old >= 0) state.conversations.splice(old,1);
    state.conversations.unshift(conversation); renderConversationList();
  }
  async function openConversation(id) {
    if (state.busy) return;
    const data = await api(`${apiBase}${id}/`);
    updateConversation(data.conversation);
    state.pending = null; $('retryPanel').hidden = true;
    $('messages').replaceChildren();
    data.messages.forEach(renderMessage);
    state.hasEarlier = data.has_more; state.before = data.messages[0]?.sequence;
    $('loadEarlier').hidden = !data.has_more;
    $('welcome').hidden = data.messages.length > 0;
    $('followups').hidden = !data.messages.length;
    showSidebar(false); scrollBottom();
    if (data.processing) showError('پاسخ این گفتگو هنوز در حال پردازشه؛ کمی بعد گفتگو رو دوباره باز کن.');
  }
  async function newConversation() {
    if (state.busy) return;
    const data = await api(apiBase,'POST',{});
    updateConversation(data.conversation);
    $('messages').replaceChildren(); $('welcome').hidden = false;
    $('loadEarlier').hidden = true; $('followups').hidden = true;
    $('retryPanel').hidden = true; state.pending = null;
    showSidebar(false); $('messageInput').focus(); scrollBottom();
  }
  function renderService(row) {
    const card = element('div',`service-card ${row.status === 'selected' ? '' : row.status === 'excluded' ? 'excluded' : 'pending'}`);
    const heading = element('div','service-category'); heading.append(element('span','',row.label),element('span','',row.status === 'selected' ? '✓ انتخاب مشاور' : row.status === 'excluded' ? 'حذف‌شده' : 'نیاز به تکمیل')); card.append(heading);
    const service = row.service;
    if (service) {
      card.append(element('h3','',service.name),element('div','service-price',money(service.cost)),element('div','service-budget',`سهم این بخش: ${money(row.allocation)}`));
      const details = element('div','service-details');
      details.append(element('div','',`آدرس: ${service.address || 'ثبت نشده'}`));
      const phoneRow = element('div','','تماس: ');
      if (service.phone && !service.is_demo && /^[+\d\s()-]+$/.test(service.phone)) { const link = element('a','',service.phone); link.href = 'tel:' + service.phone.replace(/[^+\d]/g,''); link.dir = 'ltr'; phoneRow.append(link); }
      else phoneRow.append(element('bdi','',service.phone || 'ثبت نشده'));
      details.append(phoneRow,element('div','',service.price_note));
      if (row.key === 'hall' && service.pricing_mode !== 'fixed') details.append(element('div','',`ورودی: ${money(service.base_price || 0)} · هر مهمان: ${money(service.price_per_guest || 0)}`));
      if (service.style) details.append(element('div','',`سبک: ${service.style}`));
      card.append(details,element('div','service-reason',row.reason));
      const tags = element('div','service-tags');
      if (service.is_demo) tags.append(element('span','service-tag','نمایشی · تأییدنشده'));
      if (service.price_stale) tags.append(element('span','service-tag',service.price_checked_at ? `قیمت قدیمی: ${service.price_checked_at}` : 'تاریخ قیمت نامشخص'));
      if (!service.phone || !service.address) tags.append(element('span','service-tag','اطلاعات تماس ناقص'));
      if (service.price_checked_at && !service.price_stale) details.append(element('div','',`بررسی قیمت: ${service.price_checked_at}`));
      card.append(tags);
    } else {
      card.append(element('h3','',row.status === 'excluded' ? 'طبق ترجیح شما حذف شد' : row.status === 'over_budget' ? 'گزینه متناسب با سهم بودجه پیدا نشد' : row.status === 'unpriced' ? 'قیمت نیاز به استعلام دارد' : 'هنوز خدمت ثبت نشده'),element('div','service-details',row.reason),element('div','service-budget',`سهم کنارگذاشته‌شده: ${money(row.allocation)}`));
      if (row.alternative) card.append(element('div','service-details',`گزینه خارج از پکیج: ${row.alternative.name}${row.alternative.cost !== null ? ' · ' + money(row.alternative.cost) : ''}${row.alternative.is_demo ? ' (نمایشی)' : ''}`));
    }
    return card;
  }
  function packageText(pkg) {
    const lines = [pkg.title,`بودجه: ${money(pkg.budget)} | مهمان: ${faNumber(pkg.guest_count)} | سبک: ${pkg.style}`,''];
    pkg.rows.forEach(row => {
      lines.push(`${row.label} — سهم: ${money(row.allocation)}`);
      if (row.service) lines.push(`${row.service.name} — ${money(row.service.cost)}`,`آدرس: ${row.service.address || 'ثبت نشده'}`,`تماس: ${row.service.phone || 'ثبت نشده'}`,row.service.is_demo ? 'نمایشی و تأییدنشده' : '');
      else lines.push(row.reason);
      lines.push('');
    });
    lines.push(`جمع خدمات انتخاب‌شده: ${money(pkg.total_selected)}`,`سهم خدمات تکمیل‌نشده: ${money(pkg.pending_allocation)}`,`ذخیره اضطراری: ${money(pkg.reserve)}`,`متفرقه: ${money(pkg.misc)}`,`بودجه آزاد: ${money(pkg.free_balance)}`,'',...pkg.advice,...pkg.notices);
    return lines.join('\n');
  }
  function downloadText(text, name) {
    const url = URL.createObjectURL(new Blob(['\uFEFF',text],{type:'text/plain;charset=utf-8'}));
    const link = element('a'); link.href = url; link.download = name; document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url),1000);
  }
  function renderPackage(pkg, messageId, variant = null) {
    const card = element('section','package'); card.setAttribute('aria-label','پکیج پیشنهادی عروسی');
    const heading = element('div','package-header');
    heading.append(element('div','package-eyebrow','یک برنامه، برای تمام مراسم'),element('h2','',pkg.title));
    const meta = element('div','package-meta'); meta.append(element('span','',`◈ ${money(pkg.budget)}`),element('span','',`♧ ${faNumber(pkg.guest_count)} مهمان`),element('span','',`سبک ${pkg.style}`));
    heading.append(meta,element('span','package-status',pkg.scenario ? 'برآورد مقایسه‌ای · اطلاعات مراسم اصلی تغییر نکرده' : pkg.complete ? 'تمام دسته‌های درخواستی انتخاب شدند · نیاز به تأیید نهایی' : `${faNumber(pkg.selected_count)} خدمت انتخاب شده · پکیج نیاز به تکمیل دارد`));
    card.append(heading);
    const body = element('div','package-body');
    const allocations = element('details',''); allocations.append(element('summary','service-category','تقسیم بودجه بین دسته‌ها'));
    const breakdown = element('div','budget-breakdown'); pkg.allocations.forEach(row => breakdown.append(element('span','allocation-chip',`${row.label}: ${money(row.amount)} (${faNumber(row.percent)}٪)`))); allocations.append(breakdown); body.append(allocations);
    const grid = element('div','service-grid'); pkg.rows.forEach(row => grid.append(renderService(row))); body.append(grid);
    const totals = element('div','package-totals');
    [['جمع خدمات انتخاب‌شده',pkg.total_selected,'primary-total'],['سهم بخش‌های تکمیل‌نشده',pkg.pending_allocation,''],['ذخیره اضطراری',pkg.reserve,''],['هزینه‌های متفرقه',pkg.misc,''],['بودجه آزاد',pkg.free_balance,'']].forEach(([label,value,className]) => {const row = element('div',`total-row ${className}`); row.append(element('span','',label),element('strong','',money(value))); totals.append(row);});
    body.append(totals);
    const advice = element('div','package-advice'); advice.append(element('strong','','پیشنهاد مشاور برای شما')); pkg.advice.forEach(text => advice.append(element('p','',text))); body.append(advice);
    const notices = element('div','package-notices'); pkg.notices.forEach(text => notices.append(element('p','',text))); body.append(notices);
    const actions = element('div','package-actions');
    if (messageId) actions.append(button('ذخیره در برنامه مراسم','',async event => {const target = event.currentTarget; target.disabled = true; try {await api(urls.packageApi,'POST',{message_id:messageId,...(variant ? {variant} : {})}); target.textContent = 'ذخیره شد ✓'; const link = element('a','','مشاهده در برنامه مراسم ↗'); link.href = urls.planner + '#packages'; actions.append(link);} catch(error) {showError(error.message); target.disabled = false;}}));
    if (variant && !pkg.scenario) actions.append(button('انتخاب این پکیج','',() => sendText(`پکیج ${pkg.variant_label} رو انتخاب می‌کنم`)));
    actions.append(button('دریافت متن پکیج ↗','',() => downloadText(packageText(pkg),'wedding-package.txt')),button('چاپ پکیج','',() => {document.querySelectorAll('.print-target').forEach(node => node.classList.remove('print-target')); card.closest('.message').classList.add('print-target'); allocations.open = true; window.print();}),button('عکاسی برام مهم‌تره','',() => sendText('عکاسی برام مهم‌تره؛ سهم بودجه عکاسی رو بیشتر کن و پکیج رو دوباره بچین.')),button('سبک لوکس می‌خوام','',() => sendText('سبک مراسمم لوکس باشه؛ پکیج رو با همین بودجه دوباره بچین.')));
    body.append(actions); card.append(body); return card;
  }
  function renderPackageChoices(packages, messageId) {
    const section = element('section','package-choices'); section.setAttribute('aria-label','مقایسه پکیج‌ها');
    const heading = element('div','choice-heading'); heading.append(element('span','choice-kicker','پیشنهادهای متناسب با شما'),element('h2','','پکیج‌ها رو کنار هم ببین'),element('p','','برای دیدن جزئیات و اطلاعات تماس هر گزینه، روی آن بزن. جمع‌ها فقط خدمات انتخاب‌شده را شامل می‌شوند.')); section.append(heading);
    const tabs = element('div','choice-tabs'); const panels = element('div','choice-panels'); const entries = [];
    packages.forEach((pkg,index) => {
      const tab = button('','choice-tab',() => activate(index));
      tab.append(element('span','choice-tab-label',pkg.variant_label),element('strong','',money(pkg.total_selected)),element('span','choice-tab-meta',`${faNumber(pkg.selected_count)} خدمت · ${pkg.complete ? 'تکمیل‌شده' : 'نیاز به تکمیل'}`),element('small','',pkg.variant_description || ''));
      tab.setAttribute('aria-pressed',String(index === 0));
      const panel = renderPackage(pkg,messageId,pkg.variant_key); panel.hidden = index !== 0;
      entries.push({tab,panel}); tabs.append(tab); panels.append(panel);
    });
    function activate(index) {entries.forEach((entry,i) => {entry.tab.setAttribute('aria-pressed',String(i === index)); entry.panel.hidden = i !== index;});}
    section.append(tabs,panels); return section;
  }
  function renderMessage(message, prepend = false) {
    if (message.id && document.querySelector(`[data-message-id="${message.id}"]`)) return;
    const node = element('article',`message ${message.role}`); if (message.id) node.dataset.messageId = message.id;
    const body = element('div','message-body');
    body.append(element('div','message-label',message.role === 'assistant' ? 'همراه · مشاور شما' : 'شما'),element('div','message-text',message.content));
    if (message.payload?.packages?.length) body.append(renderPackageChoices(message.payload.packages,message.id));
    else if (message.payload?.package) body.append(renderPackage(message.payload.package,message.id));
    if (message.payload?.notice) body.append(element('div','message-notice',message.payload.notice));
    for (const [key,label] of [['catalog_link','دیدن خدمات و قیمت‌ها ↗'],['planner_link','مشاهده برنامه مراسم ↗'],['economy_link','برنامه عروسی اقتصادی ↗'],['privacy_link','مدیریت اطلاعات و حریم خصوصی ↗']]) {
      const path = message.payload?.[key]; if (typeof path === 'string' && path.startsWith('/') && !path.startsWith('//')) {const link = element('a','secondary-button',label); link.href = path; body.append(link);}
    }
    if (message.id) {
      const tools = element('div','message-tools');
      if (message.created_at) {const time = element('time','',new Intl.DateTimeFormat('fa-IR',{hour:'2-digit',minute:'2-digit'}).format(new Date(message.created_at))); time.dateTime = message.created_at; tools.append(time);}
      tools.append(button('کپی متن','',async () => {try {const packages = message.payload?.packages || (message.payload?.package ? [message.payload.package] : []); await navigator.clipboard.writeText(message.content + packages.map(pkg => '\n\n' + packageText(pkg)).join('')); announce('متن کپی شد.');} catch {showError('دسترسی کپی فعال نیست؛ از خروجی گفتگو استفاده کن.');}}));
      if (message.role === 'assistant') {
        let currentRating = message.feedback?.rating;
        const ratings = [];
        for (const [rating,label] of [['helpful','مفید بود ♡'],['unhelpful','نیاز به بهبود']]) {
          const control = button(label,'',async () => {try {let note = ''; const chosen = currentRating === rating ? 'clear' : rating; if (chosen === 'unhelpful') {const value = prompt('چه چیزی در پاسخ بهتر شود؟ (اختیاری، تا ۱۰۰۰ حرف)',''); if (value === null) return; note = value.slice(0,1000);} await api(urls.messageApi + message.id + '/','POST',{rating:chosen,note}); currentRating = chosen; ratings.forEach(([key,node]) => node.setAttribute('aria-pressed',String(currentRating === key))); announce(chosen === 'clear' ? 'بازخورد حذف شد.' : 'بازخورد برای بررسی کیفیت پاسخ ذخیره شد.');} catch(error) {showError(error.message);}});
          control.setAttribute('aria-pressed',String(currentRating === rating)); ratings.push([rating,control]); tools.append(control);
        }
      }
      tools.append(button('حذف پیام','',async () => {if (state.busy || !confirm('این پرسش و پاسخ و پکیج ذخیره‌شده از همین پیام حذف شوند؟ حافظه مراسم برای جلوگیری از یادآوری این پیام پاک می‌شود؛ اطلاعات برنامه و هزینه‌های ثبت‌شده مستقل باقی می‌مانند.')) return; try {await api(urls.messageApi + message.id + '/','DELETE'); await openConversation(state.conversation.id); announce('پرسش و پاسخ حذف شد؛ حافظه مراسم پاک شد.');} catch(error) {showError(error.message);}}));
      body.append(tools);
    }
    node.append(element('span','assistant-avatar','✳'),body);
    if (prepend) $('messages').prepend(node); else $('messages').append(node);
    return node;
  }
  async function sendText(text, retry = false) {
    if (state.busy || !text.trim()) return;
    if (text.length > 4000) {showError('پیام حداکثر می‌تونه ۴۰۰۰ نویسه باشه.'); return;}
    let optimistic;
    setBusy(true); $('errorBanner').hidden = true; $('retryPanel').hidden = true;
    try {
      if (!state.conversation) {
        const data = await api(apiBase,'POST',{}); updateConversation(data.conversation);
      }
      if (!state.pending || (!retry && (state.pending.message !== text.trim() || state.pending.conversationId !== state.conversation.id))) state.pending = {message:text.trim(),client_id:crypto.randomUUID(),conversationId:state.conversation.id};
      $('welcome').hidden = true; $('followups').hidden = false;
      optimistic = renderMessage({role:'user',content:state.pending.message});
      $('messageInput').value = ''; $('messageInput').style.height = '33px'; scrollBottom();
      const data = await api(`${apiBase}${state.pending.conversationId}/messages/`,'POST',state.pending);
      optimistic.remove();
      renderMessage(data.user_message); renderMessage(data.message); updateConversation(data.conversation);
      state.pending = null;
    } catch (error) {
      if (optimistic) optimistic.remove();
      $('messageInput').value = state.pending?.message || text;
      $('retryPanel').hidden = false;
      showError(error.name === 'AbortError' ? 'دریافت پاسخ طول کشید. کمی صبر کن و «تلاش دوباره» رو بزن؛ شناسه پیام ثابت می‌مونه تا تکراری ذخیره نشه.' : error.message);
    } finally { setBusy(false); scrollBottom(); $('messageInput').focus(); }
  }
  $('messageForm').addEventListener('submit',event => {event.preventDefault(); sendText($('messageInput').value);});
  $('messageInput').addEventListener('keydown',event => {if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {event.preventDefault(); $('messageForm').requestSubmit();}});
  $('messageInput').addEventListener('input',() => {const input = $('messageInput'); input.style.height = '33px'; input.style.height = `${Math.min(input.scrollHeight,160)}px`;});
  document.querySelectorAll('[data-message]').forEach(node => node.addEventListener('click',() => sendText(node.dataset.message)));
  $('retryButton').addEventListener('click',() => sendText(state.pending?.message || $('messageInput').value,true));
  $('newChat').addEventListener('click',() => newConversation().catch(error => showError(error.message)));
  $('moreConversations').addEventListener('click',() => refreshList(true).catch(error => showError(error.message)));
  $('sidebarToggle').addEventListener('click',() => showSidebar(!$('sidebar').classList.contains('open')));
  $('sidebarOverlay').addEventListener('click',() => showSidebar(false));
  document.addEventListener('keydown',event => {if (event.key === 'Escape') showSidebar(false);});
  $('exportChat').addEventListener('click',() => {if (state.conversation) window.location.assign(`${apiBase}${state.conversation.id}/export/`);});
  $('renameChat').addEventListener('click',async () => {if (!state.conversation || state.busy) return; const title = window.prompt('عنوان گفتگو',state.conversation.title); if (!title?.trim()) return; try {const data = await api(`${apiBase}${state.conversation.id}/`,'PATCH',{title:title.trim()}); updateConversation(data.conversation);} catch(error) {showError(error.message);}});
  $('deleteChat').addEventListener('click',async () => {
    if (!state.conversation || state.busy || !window.confirm('این گفتگو و پیام‌هاش برای همیشه حذف می‌شن. حافظه مراسم باقی می‌مونه. ادامه می‌دی؟')) return;
    try {await api(`${apiBase}${state.conversation.id}/`,'DELETE'); state.conversation = null; state.pending = null; history.replaceState(null,'',window.location.pathname); $('messages').replaceChildren(); $('welcome').hidden = false; $('loadEarlier').hidden = true; $('followups').hidden = true; ['renameChat','exportChat','deleteChat'].forEach(id => $(id).hidden = true); $('chatTitle').textContent = 'یک شروع قشنگ، با برنامه‌ای روشن'; await refreshList();} catch(error) {showError(error.message);}
  });
  $('forgetMemory').addEventListener('click',async () => {
    if (state.busy || !window.confirm('اطلاعات مراسم و یادداشت‌ها از حافظه همه گفتگوها پاک می‌شن. پیام‌های قدیمی باقی می‌مونن و در پاسخ‌های بعدی استفاده نمی‌شن. ادامه می‌دی؟')) return;
    try {await api(urls.forget,'POST',{}); if (state.conversation) {state.conversation.facts = {}; renderFacts({});} await refreshList();} catch(error) {showError(error.message);}
  });
  $('loadEarlier').addEventListener('click',async () => {
    if (!state.conversation || !state.before) return;
    $('loadEarlier').disabled = true;
    try {const previousHeight = $('chatArea').scrollHeight; const data = await api(`${apiBase}${state.conversation.id}/?before=${state.before}`); data.messages.slice().reverse().forEach(message => renderMessage(message,true)); state.before = data.messages[0]?.sequence; $('loadEarlier').hidden = !data.has_more; $('chatArea').scrollTop += $('chatArea').scrollHeight - previousHeight;} catch(error) {showError(error.message);} finally {$('loadEarlier').disabled = false;}
  });
  (async () => {
    try {await refreshList(); const id = window.location.hash.slice(1); if (/^[a-f\d-]{36}$/i.test(id)) await openConversation(id); else if (state.conversations.length) await openConversation(state.conversations[0].id);}
    catch(error) {showError(error.message);}
  })();
  let searchTimer;
  $('conversationSearch').addEventListener('input',() => {clearTimeout(searchTimer); searchTimer = setTimeout(() => refreshList().catch(error => showError(error.message)),300);});
  $('openBrief').addEventListener('click',() => {if (state.busy) return; $('briefDialog').showModal(); $('briefForm').elements.budget.focus();});
  $('closeBrief').addEventListener('click',() => $('briefDialog').close());
  $('briefForm').addEventListener('submit',event => {event.preventDefault(); const data = new FormData(event.currentTarget); const message = `بودجه من ${data.get('budget')} ${data.get('unit')} است، ${data.get('guests')} مهمان دارم و شهر مراسمم ${data.get('city')} است.${data.get('style')?.trim() ? ' سبک ' + data.get('style') + ' می‌خوام.' : ''} پکیج مراسمم رو بچین.`; $('briefDialog').close(); sendText(message);});
})();
