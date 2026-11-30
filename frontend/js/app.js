document.addEventListener('DOMContentLoaded',()=>{
  const toggle=document.querySelector('.menu-toggle'); if(toggle) toggle.addEventListener('click',()=>document.querySelector('.topbar').classList.toggle('menu-open'));
  const search=document.getElementById('courseSearch'), category=document.getElementById('courseCategory');
  function filterCourses(){if(!search||!category)return;const q=search.value.toLocaleLowerCase('fr'),c=category.value;let shown=0;document.querySelectorAll('.course-card').forEach(card=>{const matchText=card.textContent.toLocaleLowerCase('fr').includes(q),matchCategory=c==='all'||card.dataset.category===c;card.hidden=!(matchText&&matchCategory);if(!card.hidden)shown++});const empty=document.getElementById('emptyState');if(empty)empty.hidden=shown!==0;}
  if(search)search.addEventListener('input',filterCourses);if(category)category.addEventListener('change',filterCourses);
  const title=document.querySelector('input[name="title"]'),slug=document.querySelector('input[name="slug"]');
  if(title&&slug&&!slug.value){title.addEventListener('input',()=>{if(!slug.dataset.manual){slug.value=title.value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')}});slug.addEventListener('input',()=>slug.dataset.manual='1');}
});
