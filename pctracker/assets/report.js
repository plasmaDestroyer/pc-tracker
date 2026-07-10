const T=['obsidian','graphite','nebula'];function applyTheme(t){if(t==='obsidian')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=t;try{localStorage.setItem('pct-theme',t)}catch(e){}}applyTheme((()=>{try{return localStorage.getItem('pct-theme')}catch(e){return null}})()||'obsidian');function cycleTheme(){const c=document.documentElement.dataset.theme||'obsidian';const n=T[(T.indexOf(c)+1)%T.length];applyTheme(n);const b=document.getElementById('themebtn');if(b)b.textContent='theme: '+n;}
function showTab(t){try{localStorage.setItem('pct-tab',t)}catch(e){}
document.querySelectorAll('.tabpane').forEach(p=>p.classList.toggle('on',p.id==='tab-'+t));
document.querySelectorAll('.tabbtn').forEach(b=>b.classList.toggle('on',b.dataset.tab===t));}
