const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const LOCAL=['localhost','127.0.0.1'].includes(location.hostname);
const params=new URLSearchParams(location.search);
let books=[],authors={};
const hue=s=>{let h=0;for(const c of s)h=(h*31+c.charCodeAt(0))%360;return h};
const bg=s=>`linear-gradient(160deg,hsl(${hue(s)} 50% 32%),hsl(${(hue(s)+40)%360} 55% 18%))`;
const get=async u=>{try{return await (await fetch(u,{cache:'no-cache'})).json()}catch(e){return []}};
async function loadAll(){books=await get('data/books.json');authors={};(await get('data/authors.json')).forEach(a=>authors[a.name]=a)}
const cover=b=>`<div class="cv">${b.cover_file?`<img src="covers/${encodeURIComponent(b.cover_file)}" alt="Cover of ${esc(b.title)}">`:`<div class="ph" style="background:${bg(b.title)}">${esc(b.title)}</div>`}</div>`;
const bio=a=>(authors[a]||{}).bio||(books.find(b=>b.author===a&&b.author_bio)||{}).author_bio||'';
const avatar=a=>(authors[a]||{}).image?`<img src="authors/${encodeURIComponent(authors[a].image)}" alt="Photo of ${esc(a)}">`:esc(a[0]);
const bookLink=b=>`book.html?id=${b.id}`;
const authorLink=a=>`author.html?name=${encodeURIComponent(a)}`;
const card=b=>`<a class="book" href="${bookLink(b)}">${cover(b)}<h3>${esc(b.title)}</h3><span>${esc(b.author)}${b.year?', '+esc(b.year):''}</span></a>`;
const noteItem=n=>`<li><b>${esc(n.title)}</b>${n.page?`<span class="pg">Page ${esc(n.page)}</span>`:''}${n.text?`<p>${esc(n.text)}</p>`:''}</li>`;
