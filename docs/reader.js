const sheets=[...document.querySelectorAll('article')];
const links=[...document.querySelectorAll('nav a')];
function mark(){
  const last=window.innerHeight+window.scrollY >= document.documentElement.scrollHeight-4;
  const here=last?sheets.length-1:sheets.reduce((n,page,i)=>page.getBoundingClientRect().top<=window.innerHeight*.29?i:n,0);
  links.forEach((a,i)=>i===here?a.setAttribute('aria-current','location'):a.removeAttribute('aria-current'));
}
mark();
window.addEventListener('scroll',mark,{passive:true});
window.addEventListener('resize',mark);
const viewer=document.querySelector('dialog'), plate=viewer.querySelector('img');
if(viewer.showModal){
  for(const a of document.querySelectorAll('.drawing')){
    a.addEventListener('click',e=>{
      if(e.metaKey||e.ctrlKey||e.shiftKey)return;
      e.preventDefault();
      plate.src=a.querySelector('img').src;
      plate.alt=a.querySelector('img').alt;
      viewer.showModal();
      viewer.querySelector('div').scrollTo(0,0);
      document.documentElement.style.overflow='hidden';
    });
  }
  viewer.querySelector('button').onclick=()=>viewer.close();
  viewer.addEventListener('click',e=>{if(e.target===viewer)viewer.close()});
  viewer.addEventListener('close',()=>document.documentElement.style.overflow='');
}
if(location.protocol==='https:' && 'serviceWorker' in navigator){
  navigator.serviceWorker.register('./sw.js').catch(()=>{});
}
// The register is a local puzzle. The code is not an authentication credential.
const issue=document.getElementById('issue');
const entry=document.getElementById('key');
const note=document.getElementById('notice');
const signed=document.getElementById('signed');
issue.addEventListener('submit',e=>{
  e.preventDefault();
  if(entry.value.trim()!=='30'){
    note.textContent='Число не збігається. Звірте показ після натискання C.';
    entry.select();
    return;
  }
  note.textContent='';
  entry.readOnly=true;
  issue.querySelector('button').hidden=true;
  signed.hidden=false;
  signed.scrollIntoView({block:'center'});
});
