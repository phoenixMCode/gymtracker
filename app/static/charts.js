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
const boundMuscleRegions = new WeakSet();

function initMuscleRecency() {
  const regionGroups = {
    traps:'Trapezius', front_delts:'Front delts', side_delts:'Side delts', chest:'Chest', serratus:'Serratus anterior',
    biceps:'Biceps', forearms:'Forearms', abs:'Abdominals', obliques:'Obliques',
    adductors:'Adductors', quads:'Quadriceps', calves:'Calves', rear_delts:'Rear delts',
    upper_back:'Rhomboids', triceps:'Triceps', lats:'Lats', lower_back:'Spinal erectors',
    glutes:'Glutes', hamstrings:'Hamstrings'
  };
  document.querySelectorAll('.muscle-recency').forEach(section => {
    const detail = section.querySelector('[data-muscle-detail]');
    const views = Array.from(section.querySelectorAll('[data-muscle-figure]'));
    let axes = {};
    try { axes = JSON.parse(section.dataset.regionAxes || '{}'); }
    catch (error) { console.error('Invalid muscle view alignment metadata.', error); }
    views.forEach(figure => {
      const inactive = figure.dataset.active !== 'true';
      figure.setAttribute('aria-hidden', String(inactive));
      figure.inert = inactive;
      const stage = figure.querySelector('.muscle-recency-stage');
      const box = stage?.querySelector('svg')?.viewBox.baseVal;
      const axis = axes[figure.dataset.muscleFigure];
      if (stage && box?.width && Number.isFinite(axis)) {
        stage.style.transform = `translateX(${(box.x + box.width / 2 - axis) / box.width * 100}%)`;
      }
    });

    if (!boundMuscleRecency.has(section)) {
      boundMuscleRecency.add(section);
      let activeView = Math.max(0, views.findIndex(figure => figure.dataset.active === 'true'));
      const showView = (next, direction) => {
        if (!views.length) return;
        activeView = (next + views.length) % views.length;
        views.forEach((figure, index) => {
          figure.dataset.active = String(index === activeView);
          figure.dataset.direction = direction;
          figure.setAttribute('aria-hidden', String(index !== activeView));
          figure.inert = index !== activeView;
        });
      };
      const viewport = section.querySelector('.muscle-recency-figures');
      let swipeStart = null;
      viewport?.addEventListener('touchstart', event => {
        if (event.touches.length === 1) swipeStart = {x:event.touches[0].clientX,y:event.touches[0].clientY};
        else swipeStart = null;
      }, {passive:true});
      viewport?.addEventListener('touchcancel', () => { swipeStart = null; }, {passive:true});
      viewport?.addEventListener('touchend', event => {
        if (!swipeStart || !event.changedTouches.length) return;
        const dx = event.changedTouches[0].clientX - swipeStart.x;
        const dy = event.changedTouches[0].clientY - swipeStart.y;
        swipeStart = null;
        if (Math.abs(dx) < 36 || Math.abs(dx) < Math.abs(dy) * 1.25) return;
        showView(activeView + (dx < 0 ? 1 : -1), dx < 0 ? 'next' : 'previous');
      }, {passive:true});
      const ageText = days => days === 0 ? 'today' : `${days} day${days === 1 ? '' : 's'} ago`;
      const selectRegion = (region, groupName) => {
        const entry = section._muscleRecency?.[groupName];
        if (!entry) return;
        section.querySelectorAll('[data-muscle][data-group]').forEach(item => {
          const selected = item.dataset.group === groupName;
          item.setAttribute('aria-pressed', String(selected));
          item.classList.toggle('is-selected', selected);
        });
        const title = document.createElement('strong');
        title.textContent = groupName;
        const description = document.createElement('span');
        description.textContent = entry.days_ago === null
          ? 'No logged history in this app'
          : `Last trained ${ageText(entry.days_ago)} (${entry.last_trained}) \u00b7 ${entry.exercise}`;
        detail?.replaceChildren(title, description);
        region.focus();
      };
      section.querySelectorAll('.muscle-recency-stage > svg').forEach(svg => {
        svg.setAttribute('role', 'presentation');
        svg.removeAttribute('aria-label');
        svg.querySelectorAll('[data-muscle]').forEach(region => {
          const name = regionGroups[region.dataset.muscle];
          if (!name) {
            region.style.display = 'none';
            region.setAttribute('aria-hidden', 'true');
            return;
          }
          region.dataset.group = name;
          region.style.fill = 'var(--muscle-neutral)';
          region.setAttribute('role', 'button');
          region.setAttribute('tabindex', '0');
          region.setAttribute('aria-pressed', 'false');
          if (!boundMuscleRegions.has(region)) {
            boundMuscleRegions.add(region);
            region.addEventListener('click', () => selectRegion(region, name));
            region.addEventListener('keydown', event => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                selectRegion(region, name);
              }
            });
          }
          if (!region.querySelector('.muscle-hit-target')) {
            Array.from(region.querySelectorAll(':scope > path')).forEach(path => {
              const target = path.cloneNode(false);
              target.setAttribute('class', 'muscle-hit-target');
              target.setAttribute('fill', 'transparent');
              target.setAttribute('stroke', 'none');
              target.setAttribute('pointer-events', 'fill');
              target.setAttribute('aria-hidden', 'true');
              region.append(target);
            });
          }
        });
      });
    }

    if (!section.dataset.muscleRecency) {
      section.setAttribute('aria-busy', 'true');
      return;
    }
    // Retained HTML carries data-recency-applied but loses its JS properties.
    // Reapply both colors and click-detail data after restoring a cached page.
    try {
      const recency = JSON.parse(section.dataset.muscleRecency);
      section._muscleRecency = recency;
      section.querySelectorAll('[data-muscle][data-group]').forEach(region => {
        const entry = recency[region.dataset.group];
        if (!entry) return;
        const color = entry.color || 'var(--muscle-neutral)';
        region.style.fill = color;
        // Set paint on the paths as well as their group so recency colors stay
        // visible across browsers when SVG nodes come back from the page cache.
        region.querySelectorAll(':scope > path:not(.muscle-hit-target)').forEach(path => {
          path.style.fill = color;
        });
        region.setAttribute('aria-label', entry.days_ago === null
          ? `${region.dataset.group}: no logged history in this app`
          : `${region.dataset.group}: last trained ${entry.days_ago} days ago with ${entry.exercise}`);
      });
      section.dataset.recencyApplied = section.dataset.muscleRecency;
      section.removeAttribute('aria-busy');
    } catch (error) {
      console.error('Unable to apply muscle recency data.', error);
      section.setAttribute('aria-busy', 'false');
      if (detail) detail.textContent = 'Muscle training details could not be loaded.';
    }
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
    const request = fetch('/overview/heavy', {
      credentials: 'same-origin', cache: 'no-store', headers: {'X-App-Navigation': '1'}
    }).then(response => {
      if (!response.ok || new URL(response.url, location.origin).pathname === '/login') {
        throw new Error('Overview details unavailable');
      }
      return response.text();
    }).then(html => {
      // Keep a successful response even when the Overview tab is no longer active.
      if (overviewDetailsRequest === request) overviewDetailsMarkup = html;
      return html;
    }).catch(error => {
      if (overviewDetailsRequest === request) overviewDetailsRequest = null;
      throw error;
    });
    overviewDetailsRequest = request;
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
        initMuscleRecency();
        overviewCoverageMarkup = fragment.dataset.muscleRecency;
      } else if (coverage && overviewCoverageMarkup) {
        coverage.dataset.muscleRecency = overviewCoverageMarkup;
        initMuscleRecency();
      }
      target.replaceChildren(...Array.from(fragment.childNodes).map(node => document.importNode(node, true)));
      target.dataset.loaded = 'true';
      target.removeAttribute('aria-busy');
      document.dispatchEvent(new CustomEvent('app:navigated'));
    } catch (error) {
      if (error.message === 'Login required') return;
      target.dataset.loading = 'false';
      target.removeAttribute('aria-busy');
      target.innerHTML = '<div class="progress-stats-retry"><span>Training details could not be loaded.</span><button type="button" data-retry-overview>Retry</button></div>';
    }
  }).finally(() => {
    target.overviewRequest = false;
    target.dataset.loading = 'false';
  });

  requestAnimationFrame(() => requestAnimationFrame(request));
};
document.addEventListener('DOMContentLoaded', loadOverviewHeavy);
document.addEventListener('app:navigated', loadOverviewHeavy);

document.addEventListener('click', event => {
  if (event.target.closest('[data-retry-overview]')) {
    overviewDetailsRequest = null;
    const target = document.getElementById('overview-heavy-content');
    if (target) { target.dataset.loaded = 'false'; target.innerHTML = '<p class="muted overview-loading">Loading training details...</p>'; }
    loadOverviewHeavy();
  }
});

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
        }).then(html => { progressStatsMarkup = html; return html; })
          .catch(error => { progressStatsResponse = null; throw error; });
      }
      const html = progressStatsMarkup || await progressStatsResponse;
      if (!html.trim()) throw new Error('Progress stats response was empty');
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
      target.dataset.error = 'true';
      const message = document.createElement('span');
      message.textContent = `Training stats could not be loaded (${error.message}).`;
      const retry = document.createElement('button');
      retry.type = 'button'; retry.dataset.retryProgressStats = '';
      retry.textContent = 'Retry';
      const state = document.createElement('div'); state.className = 'progress-stats-retry';
      state.append(message, retry); target.replaceChildren(state);
      target.setAttribute('aria-busy', 'false');
    }
  }).finally(() => { target.progressRequest = false; });
}
document.addEventListener('DOMContentLoaded', loadProgressStats);
document.addEventListener('app:navigated', loadProgressStats);
document.addEventListener('click', event => {
  if (!event.target.closest('[data-retry-progress-stats], [data-retry-progress-stats-inline]')) return;
  const target = document.getElementById('progress-visual-stats');
  if (!target || target.progressRequest) return;
  progressStatsResponse = null;
  target.dataset.error = 'false';
  target.dataset.loaded = 'false';
  target.innerHTML = '<p class="progress-stats-state" data-progress-state role="status">Loading your training stats...</p>';
  loadProgressStats();
});

document.addEventListener('click', async event => {
  const button = event.target.closest('[data-refresh-app]');
  if (!button) return;
  button.disabled = true;
  button.textContent = 'Refreshing…';
  try {
    if ('caches' in window) await Promise.all((await caches.keys()).map(key => caches.delete(key)));
  } catch (error) {
    console.warn('Could not clear this app’s browser cache.', error);
  }
  location.replace(`/account?refreshed=1&refresh=${Date.now()}`);
});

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
  let navigationToken = 0;
  let cacheGeneration = 0;
  const tabIndicatorClass = 'tab-selection-indicator';
  function tabIndicatorTarget(nav, link) {
    const navRect = nav.getBoundingClientRect();
    const linkRect = link.getBoundingClientRect();
    const maxWidth = parseFloat(getComputedStyle(document.documentElement).fontSize) * 6.5;
    const width = Math.min(linkRect.width - 6, maxWidth);
    const height = Math.max(24, linkRect.height - 16);
    return {
      x: linkRect.left - navRect.left + (linkRect.width - width) / 2,
      y: linkRect.top - navRect.top + (linkRect.height - height) / 2,
      width,
      height,
    };
  }
  function positionTabIndicator(nav, link, animate) {
    if (!nav || !link) return;
    let indicator = nav.querySelector(`.${tabIndicatorClass}`);
    if (!indicator) {
      indicator = document.createElement('span');
      indicator.className = tabIndicatorClass;
      indicator.setAttribute('aria-hidden', 'true');
      nav.append(indicator);
    }
    const target = tabIndicatorTarget(nav, link);
    if (!animate) indicator.style.transition = 'none';
    indicator.style.width = `${target.width}px`;
    indicator.style.height = `${target.height}px`;
    indicator.style.transform = `translate3d(${target.x}px,${target.y}px,0)`;
    if (!animate) requestAnimationFrame(() => { indicator.style.transition = ''; });
  }
  function initTabIndicator() {
    const nav = document.querySelector('nav.tabs');
    positionTabIndicator(nav, nav?.querySelector('a.active'), false);
  }
  function slideTabIndicator(link) {
    const nav = link.closest('nav.tabs');
    positionTabIndicator(nav, link, true);
  }
  document.addEventListener('DOMContentLoaded', initTabIndicator);
  document.addEventListener('app:navigated', initTabIndicator);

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
      bodyClass: document.body.className,
      scrollY: window.scrollY,
    });
  }

  document.addEventListener('app:calendar-moved', () => {
    cacheGeneration++;
    preparePage.pending?.clear();
    overviewDetailsRequest = null;
    overviewDetailsMarkup = null;
    overviewCoverageMarkup = null;
    shellCache.forEach((state, key) => {
      const url = new URL(key, location.origin);
      const liveWorkout = state.main instanceof Element && state.main.hasAttribute('data-workout-session-id');
      if (!liveWorkout && (url.pathname === '/calendar' || url.pathname === '/overview' || url.pathname === '/workout' || url.pathname === '/')) shellCache.delete(key);
    });
    cacheCurrent();
  });

  async function preparePage(url) {
    const key = pageKey(url);
    const generation = cacheGeneration;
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
          bodyClass: parsed.body.className,
          scrollY: 0,
        };
        if (!state.main) throw new Error('Page has no application shell');
        if (generation === cacheGeneration) shellCache.set(key, state);
        return state;
      })
      .finally(() => {
        if (preparePage.pending.get(key) === promise) preparePage.pending.delete(key);
      });
    preparePage.pending.set(key, promise);
    return promise;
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
    document.body.className = state.bodyClass || '';
    document.dispatchEvent(new CustomEvent('app:navigated'));
    bindTabLinks();
  }

  async function navigate(url, push = true, cacheCurrentPage = true) {
    const token = ++navigationToken;
    try {
      if (cacheCurrentPage) cacheCurrent();
      document.body.setAttribute('aria-busy', 'true');
      await loading.wrap(async () => {
        const state = await preparePage(url);
        if (token !== navigationToken) return;
        await loading.beforeUpdate();
        if (token !== navigationToken) return;
        if (push) history.pushState({appNavigation:true}, '', url);
        restoreState(state);
        window.scrollTo({top:state.main instanceof Element ? state.scrollY || 0 : 0, behavior:'auto'});
      });
    } catch (error) {
      if (token !== navigationToken) return;
      if (error.message !== 'Login required') location.assign(url);
    } finally {
      if (token === navigationToken) document.body.removeAttribute('aria-busy');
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
        if (link.closest('nav.tabs')) slideTabIndicator(link);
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
      ...(liveWorkoutUrl ? [liveWorkoutUrl] : []),
    ])].filter(url => new URL(url, location.origin).pathname !== location.pathname || new URL(url, location.origin).search !== location.search);
    const worker = async () => {
      while (urls.length) {
        const url = urls.shift();
        try { await preparePage(url); } catch (_) { /* Navigation can retry. */ }
      }
    };
    await Promise.all([worker(), worker()]);
    // Warm the data behind Overview as well as its shell, so muscle colors and
    // training details are ready when the user switches to that tab.
    try { await fetchOverviewDetails(); } catch (_) { /* Overview retries when opened. */ }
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
    const token = ++navigationToken;
    const state = shellCache.get(pageKey(location.href));
    if (state) {
      if (token !== navigationToken) return;
      document.body.removeAttribute('aria-busy');
      restoreState(state);
      window.scrollTo({top:state.main instanceof Element ? state.scrollY || 0 : 0, behavior:'auto'});
    } else {
      navigate(location.href, false, false);
    }
  });
})();
