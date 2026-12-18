function initCharts() {
  document.querySelectorAll('.line-chart').forEach(chart => {
  const ns = 'http://www.w3.org/2000/svg';
  const svgElement = (tag, attrs, text) => {
    const node = document.createElementNS(ns, tag);
    Object.entries(attrs || {}).forEach(([key,value]) => node.setAttribute(key,value));
    if (text !== undefined) node.textContent = text;
    return node;
  };
    let points;
    try { points = JSON.parse(chart.dataset.points).filter(p => Number.isFinite(Number(p.value)) && Number.isFinite(Date.parse(p.date))); }
    catch (_) { points = []; }
    if (!points.length) return;
    const width=360, height=220, left=52, right=16, top=20, bottom=34;
    const label=chart.dataset.label || 'Progress', units=chart.dataset.units || '';
    const format=value => Number(value).toLocaleString(undefined,{maximumFractionDigits:1});
    const values=points.map(p=>Number(p.value)), dates=points.map(p=>Date.parse(p.date));
    let min=Math.min(...values), max=Math.max(...values);
    const pad=(max-min)*.12 || Math.max(Math.abs(max)*.05,1);
    min=chart.dataset.zero === 'true' ? 0 : Math.max(0,min-pad);
    max=max+pad;
    if (units==='sets' || units==='reps') { min=Math.floor(min); max=Math.max(min+2,Math.ceil(max/2)*2); }
    const span=max-min || 1, first=Math.min(...dates), last=Math.max(...dates);
    const coords=points.map((p,i)=>[
      first===last ? (left+width-right)/2 : left+(dates[i]-first)/(last-first)*(width-left-right),
      height-bottom-(Number(p.value)-min)/span*(height-top-bottom)
    ]);
    const svg=svgElement('svg',{viewBox:`0 0 ${width} ${height}`,role:'group','aria-label':`${label} in ${units}`});
    for(let i=0;i<3;i++) {
      const value=min+span*i/2, y=height-bottom-(height-top-bottom)*i/2;
      svg.append(svgElement('line',{x1:left,y1:y,x2:width-right,y2:y,class:'chart-grid'}));
      svg.append(svgElement('text',{x:left-7,y:y+4,'text-anchor':'end'},format(value)));
    }
    svg.append(svgElement('text',{x:left,y:height-9},points[0].date.slice(5)));
    if(points.length>1) svg.append(svgElement('text',{x:width-right,y:height-9,'text-anchor':'end'},points.at(-1).date.slice(5)));
    if(coords.length>1) svg.append(svgElement('path',{d:coords.map(([x,y],i)=>`${i?'L':'M'} ${x} ${y}`).join(' ')}));
    const readout=document.createElement('div');
    readout.className='chart-readout';readout.setAttribute('aria-live','polite');
    const show=i=>{ readout.textContent=`${points[i].date}: ${format(points[i].value)} ${units}`; };
    coords.forEach(([x,y],i)=>{
      const point=svgElement('circle',{cx:x,cy:y,r:5,tabindex:0,role:'button','aria-label':`${points[i].date}: ${format(points[i].value)} ${units}`});
      point.append(svgElement('title',{},`${points[i].date}: ${format(points[i].value)} ${units}`));
      point.addEventListener('click',()=>show(i));point.addEventListener('focus',()=>show(i));
      point.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();show(i);}});
      svg.append(point);
    });
    // Tapping anywhere on the plot selects the nearest date, including on small phone screens.
    svg.addEventListener('click',event=>{
      const bounds=svg.getBoundingClientRect();
      const x=(event.clientX-bounds.left)/bounds.width*width;
      let nearest=0;
      coords.forEach((coord,i)=>{if(Math.abs(coord[0]-x)<Math.abs(coords[nearest][0]-x)) nearest=i;});
      show(nearest);
    });
    const readoutTarget = chart.dataset.collapseReadout === 'true'
      ? chart.closest('.overview-slide')?.querySelector('.overview-slide-explanation')
      : null;
    chart.replaceChildren(svg);
    if (readoutTarget) readoutTarget.append(readout);
    else chart.append(readout);
    show(points.length-1);
  });
}
document.addEventListener('DOMContentLoaded', initCharts);
document.addEventListener('app:navigated', initCharts);

function initMuscleWheel() {
  const categoryHues={Chest:350,Abs:28,Back:145,Arms:215,Shoulders:275,Legs:185,Other:45};
  const shadeLightness=[45,55,65,75];
  document.querySelectorAll('.muscle-wheel').forEach(wheel=>{
    if(wheel.dataset.rendered==='true') return;
    const groups=JSON.parse(wheel.dataset.values);
    const total=groups.reduce((sum,group)=>sum+group.sets,0);
    if(!total) return;
    const ns='http://www.w3.org/2000/svg', radius=68, circumference=2*Math.PI*radius;
    const svg=document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 200 200');
    svg.setAttribute('role','presentation');
    svg.setAttribute('aria-hidden','true');
    let offset=0;
    groups.forEach((group,index)=>{
      const length=group.sets/total*circumference;
      const hue=categoryHues[group.category]??categoryHues.Other;
      const lightness=shadeLightness[group.shade_index%shadeLightness.length];
      const color=`hsl(${hue}, 72%, ${lightness}%)`;
      const circle=document.createElementNS(ns,'circle');
      circle.setAttribute('cx','100');circle.setAttribute('cy','100');circle.setAttribute('r',String(radius));
      circle.setAttribute('fill','none');circle.setAttribute('stroke',color);
      circle.setAttribute('stroke-width','28');circle.setAttribute('stroke-dasharray',`${length} ${circumference-length}`);
      circle.setAttribute('stroke-dashoffset',String(-offset));circle.setAttribute('transform','rotate(-90 100 100)');
      svg.append(circle);
      const legend=document.querySelector(`.muscle-wheel-legend [data-wheel-index="${index}"] span`);
      if(legend) legend.style.backgroundColor=color;
      offset+=length;
    });
    const label=document.createElementNS(ns,'text');
    label.setAttribute('x','100');label.setAttribute('y','94');label.setAttribute('text-anchor','middle');label.setAttribute('class','wheel-total-label');
    label.textContent='Last 30 days';
    const count=document.createElementNS(ns,'text');
    count.setAttribute('x','100');count.setAttribute('y','119');count.setAttribute('text-anchor','middle');count.setAttribute('class','wheel-total-count');
    count.textContent=`${total} sets`;
    svg.append(label,count);
    wheel.replaceChildren(svg);
    wheel.dataset.rendered='true';
  });
}
document.addEventListener('DOMContentLoaded', initMuscleWheel);
document.addEventListener('app:navigated', initMuscleWheel);

const boundOverviewDecks = new WeakSet();

function initOverviewDeck() {
  const deck = document.querySelector('[data-overview-deck]');
  if (!deck || boundOverviewDecks.has(deck)) return;
  boundOverviewDecks.add(deck);

  const slides = Array.from(deck.querySelectorAll('[data-overview-slide]'));
  const status = deck.querySelector('[data-overview-status]');
  if (!slides.length || !status) return;

  let activeIndex = 0;
  const show = index => {
    activeIndex = (index + slides.length) % slides.length;
    slides.forEach((slide, slideIndex) => {
      if (slideIndex !== activeIndex) {
        slide.querySelectorAll('details[open]').forEach(details => {
          details.open = false;
        });
      }
      slide.hidden = slideIndex !== activeIndex;
      slide.setAttribute('aria-hidden', String(slideIndex !== activeIndex));
    });
    status.textContent = slides[activeIndex].dataset.overviewSlide;
  };

  show(0);
  deck.querySelector('[data-overview-previous]')?.addEventListener('click', () => show(activeIndex - 1));
  deck.querySelector('[data-overview-next]')?.addEventListener('click', () => show(activeIndex + 1));
}

document.addEventListener('DOMContentLoaded', initOverviewDeck);
document.addEventListener('app:navigated', initOverviewDeck);

const boundMuscleRecency = new WeakSet();

function initMuscleRecency() {
  const regionGroups = {
    traps: 'Trapezius',
    front_delts: 'Front delts',
    chest: 'Chest',
    serratus: 'Serratus anterior',
    biceps: 'Biceps',
    forearms: 'Forearms',
    abs: 'Abdominals',
    obliques: 'Obliques',
    adductors: 'Adductors',
    quads: 'Quadriceps',
    calves: 'Calves',
    rear_delts: 'Rear delts',
    upper_back: 'Rhomboids',
    triceps: 'Triceps',
    lats: 'Lats',
    lower_back: 'Spinal erectors',
    glutes: 'Glutes',
    hamstrings: 'Hamstrings'
  };
  document.querySelectorAll('[data-muscle-recency]').forEach(section => {
    if (boundMuscleRecency.has(section)) return;
    boundMuscleRecency.add(section);

    const recency = JSON.parse(section.dataset.muscleRecency);
    const regionAxes = JSON.parse(section.dataset.regionAxes);
    const detail = section.querySelector('[data-muscle-detail]');
    const views = Array.from(section.querySelectorAll('[data-muscle-figure]'));
    views.forEach(figure => {
      const stage = figure.querySelector('.muscle-recency-stage');
      const svg = stage.querySelector('svg');
      const viewBox = svg.viewBox.baseVal;
      const axis = regionAxes[figure.dataset.muscleFigure];
      if (!Number.isFinite(axis)) throw new Error(`Missing axis for ${figure.dataset.muscleFigure} muscle view`);
      const shift = (viewBox.x + viewBox.width / 2 - axis) / viewBox.width * 100;
      stage.style.transform = `translateX(${shift}%)`;
    });
    const selectView = name => {
      const previous = views.find(view => view.dataset.active === 'true');
      views.forEach(view => {
        const active = view.dataset.muscleFigure === name;
        view.dataset.direction = name === 'back' ? 'next' : 'previous';
        view.dataset.active = String(active);
      });
      section.querySelectorAll('[data-muscle-view]').forEach(button => {
        button.setAttribute('aria-pressed', String(button.dataset.muscleView === name));
      });
    };
    section.querySelectorAll('[data-muscle-view]').forEach(button => {
      button.addEventListener('click', () => selectView(button.dataset.muscleView));
    });
    let touchStart = null;
    const art = section.querySelector('.muscle-recency-figures');
    art.addEventListener('pointerdown', event => {
      if (event.pointerType === 'mouse' || event.target.closest('[data-muscle]')) return;
      touchStart = {x: event.clientX, y: event.clientY};
    }, {passive: true});
    art.addEventListener('pointerup', event => {
      if (!touchStart) return;
      const dx = event.clientX - touchStart.x;
      const dy = event.clientY - touchStart.y;
      touchStart = null;
      if (Math.abs(dx) < 45 || Math.abs(dx) < Math.abs(dy) * 1.25) return;
      const active = views.findIndex(view => view.dataset.active === 'true');
      const next = (active + (dx < 0 ? 1 : -1) + views.length) % views.length;
      selectView(views[next].dataset.muscleFigure);
    }, {passive: true});
    art.addEventListener('pointercancel', () => { touchStart = null; }, {passive: true});

    const ageText = days => days === 0 ? 'today' : `${days} day${days === 1 ? '' : 's'} ago`;
    const selectRegion = (region, groupName) => {
      const entry = recency[groupName];
      section.querySelectorAll('[data-muscle][data-group]').forEach(item => {
        const selected = item.dataset.group === groupName;
        item.setAttribute('aria-pressed', String(selected));
        item.classList.toggle('is-selected', selected);
      });
      const title = document.createElement('strong');
      title.textContent = groupName;
      const description = document.createElement('span');
      description.textContent = entry.days_ago === null
        ? 'No logged history'
        : `Last trained ${ageText(entry.days_ago)} (${entry.last_trained}) · ${entry.exercise}`;
      detail.replaceChildren(title, description);
      region.focus();
    };
    section.querySelectorAll('.muscle-recency-stage > svg').forEach(svg => {
      svg.setAttribute('role', 'presentation');
      svg.removeAttribute('aria-label');
      svg.querySelectorAll('[data-muscle]').forEach(region => {
        const groupName = regionGroups[region.dataset.muscle];
        if (!groupName) {
          region.style.display = 'none';
          region.setAttribute('aria-hidden', 'true');
          return;
        }
        const entry = recency[groupName];
        region.dataset.group = groupName;
        region.style.fill = entry.color;
        region.style.fillOpacity = '.5';
        region.setAttribute('role', 'button');
        region.setAttribute('tabindex', '0');
        region.setAttribute('aria-pressed', 'false');
        region.setAttribute('aria-label', entry.days_ago === null
          ? `${groupName}: no logged history`
          : `${groupName}: last trained ${ageText(entry.days_ago)} with ${entry.exercise}`);
        Array.from(region.querySelectorAll('path')).forEach(path => {
          const hitTarget = path.cloneNode(false);
          hitTarget.setAttribute('class', 'muscle-hit-target');
          hitTarget.setAttribute('fill', 'transparent');
          hitTarget.setAttribute('stroke', 'none');
          hitTarget.setAttribute('pointer-events', 'fill');
          hitTarget.setAttribute('aria-hidden', 'true');
          region.append(hitTarget);
        });
        region.addEventListener('click', () => selectRegion(region, groupName));
        region.addEventListener('keydown', event => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            selectRegion(region, groupName);
          }
        });
      });
    });
  });
}
document.addEventListener('DOMContentLoaded', initMuscleRecency);
document.addEventListener('app:navigated', initMuscleRecency);

let overviewDetailsRequest;
let overviewDetailsMarkup;
let overviewCoverageMarkup;
let progressStatsMarkup;
let progressStatsResponse;
const loading = (() => {
  let timer;
  let pending = 0;
  let pendingStartedAt = 0;
  let revealPromise;
  const veil = () => document.querySelector('.page-loading-veil');
  const reveal = () => {
    const overlay = veil();
    if (!overlay || overlay.dataset.visible === 'true') return;
    overlay.dataset.visible = 'true';
    overlay.setAttribute('aria-hidden', 'false');
    revealPromise = new Promise(resolve => {
      window.requestAnimationFrame(() => window.requestAnimationFrame(resolve));
    });
  };
  const begin = () => {
    if (!pending) {
      pendingStartedAt = Date.now();
      revealPromise = null;
      timer = window.setTimeout(() => { if (pending) reveal(); }, 500);
    }
    pending += 1;
  };
  const end = () => {
    pending = Math.max(0, pending - 1);
    if (!pending) {
      window.clearTimeout(timer);
      if (veil()) {
        veil().dataset.visible = 'false';
        veil().setAttribute('aria-hidden', 'true');
      }
      revealPromise = null;
    }
  };
  const beforeUpdate = async () => {
    const overlay = veil();
    if (!pending || Date.now() - pendingStartedAt < 500 || !overlay) return;
    window.clearTimeout(timer);
    reveal();
    if (revealPromise) await revealPromise;
  };
  const wrap = async operation => {
    begin();
    try { return await (typeof operation === 'function' ? operation() : operation); }
    finally { end(); }
  };
  window.addEventListener('app:loading-start', begin);
  window.addEventListener('app:loading-end', end);
  return {wrap, beforeUpdate};
})();

function fetchOverviewDetails() {
  if (!overviewDetailsRequest) {
    overviewDetailsRequest = fetch('/overview/heavy', {
      credentials: 'same-origin', cache: 'no-store', headers: {'X-App-Navigation': '1'}
    }).then(response => {
      if (!response.ok || new URL(response.url, location.origin).pathname === '/login') {
        throw new Error('Overview details unavailable');
      }
      return response.text();
    }).catch(error => {
      overviewDetailsRequest = null;
      throw error;
    });
  }
  return overviewDetailsRequest;
}

const loadOverviewHeavy = () => {
  if (location.pathname !== '/overview') return;
  const target = document.getElementById('overview-heavy-content');
  if (!target || target.dataset.loaded === 'true' || target.overviewRequest) return;
  target.overviewRequest = true;
  target.dataset.loading = 'true';
  target.setAttribute('aria-busy', 'true');

  const request = () => loading.wrap(async () => {
    try {
      const html = overviewDetailsMarkup || await fetchOverviewDetails();
      if (location.pathname !== '/overview' || !target.isConnected) return;
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      const fragment = parsed.getElementById('overview-heavy-content');
      if (!fragment) throw new Error('Overview response has no heavy content fragment');
      await loading.beforeUpdate();
      const coverage = document.querySelector('.muscle-recency');
      if (coverage && fragment.dataset.muscleRecency) {
        coverage.dataset.muscleRecency = fragment.dataset.muscleRecency;
        coverage.setAttribute('aria-busy', 'false');
        overviewCoverageMarkup = fragment.dataset.muscleRecency;
      } else if (coverage && overviewCoverageMarkup) {
        coverage.dataset.muscleRecency = overviewCoverageMarkup;
        coverage.setAttribute('aria-busy', 'false');
      }
      target.replaceChildren(...Array.from(fragment.childNodes).map(node => document.importNode(node, true)));
      target.dataset.loaded = 'true';
      target.removeAttribute('aria-busy');
      overviewDetailsMarkup = html;
      document.dispatchEvent(new CustomEvent('app:navigated'));
    } catch (error) {
      if (error.message === 'Login required') return;
      target.dataset.loading = 'false';
      target.removeAttribute('aria-busy');
      target.innerHTML = '<p class="muted overview-loading">Training details could not be loaded.</p>';
    }
  }).finally(() => {
    target.overviewRequest = false;
    target.dataset.loading = 'false';
  });

  requestAnimationFrame(() => requestAnimationFrame(request));
};
document.addEventListener('DOMContentLoaded', loadOverviewHeavy);
document.addEventListener('app:navigated', loadOverviewHeavy);

function loadProgressStats() {
  if (location.pathname !== '/progress' || new URLSearchParams(location.search).has('exercise_id')) return;
  const target = document.getElementById('progress-visual-stats');
  if (!target || target.dataset.loaded === 'true' || target.progressRequest) return;
  target.progressRequest = true;
  target.setAttribute('aria-busy', 'true');
  loading.wrap(async () => {
    try {
      if (!progressStatsMarkup && !progressStatsResponse) {
        progressStatsResponse = fetch('/progress/stats', {
          credentials: 'same-origin', cache: 'no-store', headers: {'X-App-Navigation': '1'}
        }).then(async response => {
          if (!response.ok || new URL(response.url, location.origin).pathname === '/login') throw new Error(`Progress stats unavailable (${response.status})`);
          return response.text();
        }).catch(error => { progressStatsResponse = null; throw error; });
      }
      const html = progressStatsMarkup || await progressStatsResponse;
      if (!target.isConnected || location.pathname !== '/progress') return;
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      await loading.beforeUpdate();
      target.replaceChildren(...Array.from(parsed.body.childNodes).map(node => document.importNode(node, true)));
      target.dataset.loaded = 'true';
      target.setAttribute('aria-busy', 'false');
      progressStatsMarkup = target.innerHTML;
      document.dispatchEvent(new CustomEvent('app:navigated'));
    } catch (error) {
      console.error('Unable to load Progress training stats.', error);
      target.innerHTML = '<p class="muted">Training stats could not be loaded. Reopen Progress to try again.</p>';
      target.setAttribute('aria-busy', 'false');
    }
  }).finally(() => { target.progressRequest = false; });
}
document.addEventListener('DOMContentLoaded', loadProgressStats);
document.addEventListener('app:navigated', loadProgressStats);

const boundExerciseSearches = new WeakSet();

function initExerciseSearch() {
  document.querySelectorAll('[data-exercise-search]').forEach(input => {
    if (boundExerciseSearches.has(input)) return;
    const select = document.getElementById(input.getAttribute('aria-controls'));
    if (!select) return;
    boundExerciseSearches.add(input);
    const status = document.getElementById(input.dataset.statusTarget);
    const options = Array.from(select.options).filter(option => option.value && option.textContent.trim());
    const promptText = select.dataset.prompt || 'Choose an exercise';
    const filter = () => {
      const query = input.value.trim().toLocaleLowerCase();
      const previousValue = select.value;
      const matches = options.filter(option => option.textContent.toLocaleLowerCase().includes(query));
      const placeholder = document.createElement('option');
      placeholder.value = '';
      placeholder.disabled = true;
      placeholder.textContent = matches.length ? promptText : query ? 'No matching exercises' : 'No named exercises available';
      select.replaceChildren(placeholder, ...matches.map(option => {
        const clone = option.cloneNode(true);
        return clone;
      }));
      const suggestionList = input.dataset.list ? document.getElementById(input.dataset.list) : null;
      if (suggestionList) suggestionList.replaceChildren(...matches.map(option => {
        const suggestion = document.createElement('option');
        suggestion.value = option.textContent.trim();
        return suggestion;
      }));
      const exactMatch = matches.find(option => option.textContent.trim().toLocaleLowerCase() === query);
      if (input.dataset.autoSelect === 'true' && exactMatch) select.value = exactMatch.value;
      else if (matches.some(option => option.value === previousValue)) select.value = previousValue;
      else select.value = '';
      if (status) status.textContent = query
        ? matches.length ? `${matches.length} matching exercises.` : 'No matches. Try another name.'
        : '';
    };
    input.addEventListener('input', filter);
    if (input.dataset.autoSelect === 'true') {
      input.closest('form')?.addEventListener('submit', event => {
        const query = input.value.trim().toLocaleLowerCase();
        const match = options.find(option => option.textContent.trim().toLocaleLowerCase() === query);
        if (!match) {
          event.preventDefault();
          if (status) status.textContent = 'Choose a workout name from the suggestions.';
          input.focus();
          return;
        }
        select.value = match.value;
      });
    }
    filter();
  });
}
document.addEventListener('DOMContentLoaded', initExerciseSearch);
document.addEventListener('app:navigated', initExerciseSearch);

(() => {
  const shellCache = new Map();
  const boundTabLinks = new WeakSet();
  const pageKey = url => {
    const parsed = new URL(url, location.origin);
    const sessionId = parsed.searchParams.get('session_id');
    if (parsed.pathname === '/' && sessionId) return `/?session_id=${sessionId}`;
    return `${parsed.pathname}${parsed.search}`;
  };

  function cacheCurrent() {
    const shell = document.querySelector('main.shell');
    if (!shell) return;
    const liveWorkout = shell.hasAttribute('data-workout-session-id');
    shellCache.set(pageKey(location.href), {
      // Keep the live logger node itself so form values, listeners and in-flight UI state survive tab switches.
      main: liveWorkout ? shell : shell.outerHTML,
      nav: document.querySelector('nav.tabs')?.outerHTML,
      resume: document.querySelector('.resume-workout-bar')?.outerHTML,
      account: document.querySelector('.account-toolbar')?.outerHTML,
      title: document.title,
      scripts: Array.from(document.querySelectorAll('script')).filter(script => !script.src).map(script => script.textContent),
      scrollY: window.scrollY,
    });
  }

  async function preparePage(url) {
    const key = pageKey(url);
    if (shellCache.has(key)) return shellCache.get(key);
    if (!preparePage.pending) preparePage.pending = new Map();
    if (preparePage.pending.has(key)) return preparePage.pending.get(key);
    const promise = fetch(url, {credentials:'same-origin', cache:'no-store', headers:{'X-App-Navigation':'1'}})
      .then(response => {
        if (!response.ok) throw new Error(`Page request failed: ${response.status}`);
        if (new URL(response.url, location.origin).pathname === '/login') {
          location.assign('/login');
          throw new Error('Login required');
        }
        return response.text();
      })
      .then(html => {
        const parsed = new DOMParser().parseFromString(html, 'text/html');
        parsed.querySelectorAll('link[rel="stylesheet"]').forEach(link => {
          if (!Array.from(document.querySelectorAll('link[rel="stylesheet"]')).some(existing => existing.href === link.href)) {
            document.head.append(document.importNode(link, true));
          }
        });
        const state = {
          main: parsed.querySelector('main.shell')?.outerHTML,
          nav: parsed.querySelector('nav.tabs')?.outerHTML,
          resume: parsed.querySelector('.resume-workout-bar')?.outerHTML,
          account: parsed.querySelector('.account-toolbar')?.outerHTML,
          title: parsed.querySelector('title')?.textContent || document.title,
          scripts: Array.from(parsed.querySelectorAll('script')).filter(script => !script.src).map(script => script.textContent),
        scrollY: 0,
        };
        if (!state.main) throw new Error('Page has no application shell');
        shellCache.set(key, state);
        return state;
      })
      .finally(() => preparePage.pending.delete(key));
    preparePage.pending.set(key, promise);
    return promise;
  }

  function executeScripts(scripts) {
    if (!scripts) return;
    scripts.forEach(source => {
      if (!source.trim()) return;
      const script = document.createElement('script');
      script.textContent = `(function(){${source}\n})();`;
      document.body.append(script);
      script.remove();
    });
  }

  function restoreState(state) {
    const currentMain = document.querySelector('main.shell');
    let nextMain;
    if (typeof state.main === 'string') {
      const template = document.createElement('template');
      template.innerHTML = state.main;
      nextMain = template.content.firstElementChild;
    } else {
      nextMain = state.main;
      nextMain.hidden = false;
    }
    currentMain.replaceWith(nextMain);
    if (state.account) {
      const currentAccount = document.querySelector('.account-toolbar');
      const accountTemplate = document.createElement('template');
      accountTemplate.innerHTML = state.account;
      if (currentAccount) currentAccount.replaceWith(accountTemplate.content.firstElementChild);
      else document.body.insertBefore(accountTemplate.content.firstElementChild, document.querySelector('nav.tabs'));
    }
    if (state.nav) {
      const currentNav = document.querySelector('nav.tabs');
      const navTemplate = document.createElement('template');
      navTemplate.innerHTML = state.nav;
      if (currentNav) currentNav.replaceWith(navTemplate.content.firstElementChild);
      else document.body.insertBefore(navTemplate.content.firstElementChild, document.querySelector('main.shell'));
    }
    const currentResume = document.querySelector('.resume-workout-bar');
    if (state.resume) {
      const resumeTemplate = document.createElement('template');
      resumeTemplate.innerHTML = state.resume;
      if (currentResume) currentResume.replaceWith(resumeTemplate.content.firstElementChild);
      else document.body.insertBefore(resumeTemplate.content.firstElementChild, document.querySelector('main.shell'));
    } else if (currentResume) {
      currentResume.remove();
    }
    document.title = state.title;
    executeScripts(state.scripts);
    document.dispatchEvent(new CustomEvent('app:navigated'));
    bindTabLinks();
  }

  async function navigate(url, push = true, cacheCurrentPage = true) {
    try {
      if (cacheCurrentPage) cacheCurrent();
      document.body.setAttribute('aria-busy', 'true');
      await loading.wrap(async () => {
        const state = await preparePage(url);
        if (push) history.pushState({appNavigation:true}, '', url);
        await loading.beforeUpdate();
        restoreState(state);
        window.scrollTo({top:state.main instanceof Element ? state.scrollY || 0 : 0, behavior:'auto'});
      });
    } catch (error) {
      if (error.message !== 'Login required') location.assign(url);
    } finally {
      document.body.removeAttribute('aria-busy');
    }
  }

  function bindTabLinks() {
    document.querySelectorAll('nav.tabs a, .resume-workout-bar a').forEach(link => {
      if (boundTabLinks.has(link)) return;
      boundTabLinks.add(link);
      const prefetch = () => {
        if (pageKey(link.href) !== pageKey(location.href)) preparePage(link.href).catch(() => {});
      };
      link.addEventListener('pointerenter', prefetch, {passive:true});
      link.addEventListener('pointerdown', prefetch, {passive:true});
      link.addEventListener('focus', prefetch);
      link.addEventListener('click', event => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        if (pageKey(link.href) === pageKey(location.href)) return;
        navigate(link.href);
      });
    });
  }

  cacheCurrent();
  bindTabLinks();

  // Warm private page shells after the first paint, with bounded concurrency.
  // These stay in memory only; normal POST navigations discard this cache.
  async function preloadPages() {
    if (!document.querySelector('nav.tabs')) return;
    const liveWorkoutUrl = document.querySelector('.resume-workout-bar a[href]')?.href;
    const urls = [...new Set([
      ...Array.from(document.querySelectorAll('nav.tabs a'), link => link.href),
      ...Array.from(document.querySelectorAll('a[href^="/"]'), link => link.href).filter(href => { const url = new URL(href); return !url.searchParams.has('session_id') && !url.pathname.includes('/file'); }),
      ...(liveWorkoutUrl ? [liveWorkoutUrl] : []),
      ...['/program','/history','/calendar','/progress','/overview','/videos','/coaching','/coaching/chat','/imports','/account'].map(path => new URL(path, location.origin).href),
    ])];
    const worker = async () => {
      while (urls.length) {
        const url = urls.shift();
        try { await preparePage(url); } catch (_) { /* Navigation can retry. */ }
      }
    };
    await Promise.all([worker(), worker(), worker()]);
  }
  window.addEventListener('load', () => {
    window.setTimeout(preloadPages, 0);
  }, {once: true});

  document.addEventListener('submit', event => {
    if (event.target.matches('form[method="post"], form[method="POST"]')) {
      shellCache.clear();
      overviewDetailsRequest = null;
      overviewDetailsMarkup = null;
      overviewCoverageMarkup = null;
      progressStatsMarkup = null;
      progressStatsResponse = null;
    }
  }, true);

  window.addEventListener('popstate', () => {
    const state = shellCache.get(pageKey(location.href));
    if (state) {
      restoreState(state);
      window.scrollTo({top:state.main instanceof Element ? state.scrollY || 0 : 0, behavior:'auto'});
    } else {
      navigate(location.href, false, false);
    }
  });
})();
