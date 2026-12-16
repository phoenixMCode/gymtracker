function initCalendarDrag() {
  const dropForm=document.getElementById('calendar-drop-form');
  if(!dropForm) return;

  function submitMove(mode,position,targetDate) {
    if(!targetDate) return;
    dropForm.elements.mode.value=mode;
    dropForm.elements.position.value=position || '';
    dropForm.elements.target_date.value=targetDate;
    dropForm.requestSubmit();
  }

  document.querySelectorAll('[data-calendar-drag]').forEach(handle=>{
    if(handle.dataset.dragBound==='true') return;
    handle.dataset.dragBound='true';
    const mode=handle.dataset.calendarDrag;
    const position=handle.dataset.position || '';
    handle.addEventListener('dragstart',event=>{
      event.dataTransfer.setData('text/plain',JSON.stringify({mode,position}));
      event.dataTransfer.effectAllowed='move';
    });
    handle.addEventListener('pointerdown',event=>{
      if(event.pointerType==='mouse' || event.button!==0) return;
      const startX=event.clientX,startY=event.clientY;
      let dragging=false;
      const move=moveEvent=>{
        if(Math.hypot(moveEvent.clientX-startX,moveEvent.clientY-startY)<8) return;
        dragging=true;
        moveEvent.preventDefault();
        document.querySelectorAll('.calendar-day.is-drop-target').forEach(day=>day.classList.remove('is-drop-target'));
        const target=document.elementFromPoint(moveEvent.clientX,moveEvent.clientY)?.closest('[data-calendar-day]');
        target?.classList.add('is-drop-target');
      };
      const finish=endEvent=>{
        document.removeEventListener('pointermove',move);
        document.removeEventListener('pointerup',finish);
        if(!dragging) return;
        const target=document.elementFromPoint(endEvent.clientX,endEvent.clientY)?.closest('[data-calendar-day]');
        document.querySelectorAll('.calendar-day.is-drop-target').forEach(day=>day.classList.remove('is-drop-target'));
        if(target) submitMove(mode,position,target.dataset.date);
      };
      document.addEventListener('pointermove',move,{passive:false});
      document.addEventListener('pointerup',finish,{once:true});
    });
  });

  document.querySelectorAll('[data-calendar-day]').forEach(day=>{
    day.addEventListener('dragover',event=>{event.preventDefault();day.classList.add('is-drop-target');});
    day.addEventListener('dragleave',()=>day.classList.remove('is-drop-target'));
    day.addEventListener('drop',event=>{
      event.preventDefault();
      day.classList.remove('is-drop-target');
      try {
        const value=JSON.parse(event.dataTransfer.getData('text/plain'));
        submitMove(value.mode,value.position,day.dataset.date);
      } catch (_) {}
    });
  });
}

document.addEventListener('DOMContentLoaded',initCalendarDrag);
document.addEventListener('app:navigated',initCalendarDrag);
