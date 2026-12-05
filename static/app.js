"use strict";
const $=s=>document.querySelector(s);
const kinds={scope:"Phạm vi ra đề",objective:"Yêu cầu cần đạt",book:"SGK / Ngữ liệu",template:"Mẫu trường"};
const types={mcq:"Trắc nghiệm",essay:"Tự luận"};
const screens=[["home","Hồ sơ đề"],["sources","Tài liệu"],["scope","Duyệt phạm vi"],["matrix","Ma trận & đặc tả"],["questions","Câu hỏi & đáp án"],["review","Kiểm tra & xuất"],["bank","Kho câu hỏi"],["history","Mẫu & phiên bản"]];
let item=null, projects=[], view="home", dirty=false, working=false, report=null, versions=[], bank=[], mediaFilter="", sourceSearch="", bankFilter="", popTimer, aiEnabled=false;
const uid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,"0")).join("");
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const score=n=>Number.isFinite(n)?(n/100).toLocaleString("vi-VN",{maximumFractionDigits:2}):"—";
const machineScore=x=>(Number(x||0)/100).toFixed(2);
const value=(path,root=item?.project)=>path.split(".").reduce((o,k)=>o?.[k],root);
const base=()=>"/api/projects/"+item.project.id;
const eattr=s=>esc(s);
const btn=(label,action,cls="",args="",disabled=false)=>`<button type="button" data-act="${action}" class="${cls}" ${args} ${disabled?"disabled":""}>${label}</button>`;
const field=(name,path,{type="text",placeholder="",max="",value:v=value(path)}={})=>`<label class="field">${name}<input type="${type}" data-bind="${path}" value="${esc(v)}" placeholder="${esc(placeholder)}" ${max?`maxlength="${max}"`:""}></label>`;
const num=(name,path,points=false)=>`<label class="field">${name}<input type="number" min="${points?"0.01":"1"}" max="${points?"1000":"100000"}" step="${points?".01":"1"}" data-bind="${path}" data-unit="${points?"points":"int"}" value="${points?machineScore(value(path)):esc(value(path))}"></label>`;
const area=(name,path,placeholder="",v=value(path))=>`<label class="field">${name}<textarea data-bind="${path}" placeholder="${esc(placeholder)}">${esc(v)}</textarea></label>`;
const options=(choices,v)=>choices.map(([key,label])=>`<option value="${esc(key)}" ${String(v)===String(key)?"selected":""}>${esc(label)}</option>`).join("");
const select=(name,path,choices)=>`<label class="field">${name}<select aria-label="${esc(name)}" data-bind="${path}">${options(choices,value(path))}</select></label>`;
const checkBox=(name,path)=>`<label class="row"><input type="checkbox" data-bind="${path}" ${value(path)?"checked":""}> ${name}</label>`;
const download=(label,path,style="")=>`<a class="download ${style}" href="${esc(path)}" download>${label}</a>`;
const paragraph=(s)=>`<div class="preview">${esc(s)}</div>`;
const heading=(k,h,p)=>`<div class="eyebrow">${k}</div><h1>${h}</h1><p class="lede">${p}</p>`;
const empty=s=>`<p class="empty">${s}</p>`;
const panel=s=>`<section class="panel">${s}</section>`;
function current(){return item?.project}
function toast(s,error=false){const n=$("#notice");n.textContent=s;n.hidden=false;n.className=error?"error flash":"flash";clearTimeout(popTimer);popTimer=setTimeout(()=>{n.hidden=true},6500)}
async function request(url,method="GET",payload){
  const r=await fetch(url,{method,headers:payload?{"Content-Type":"application/json"}:{},body:payload?JSON.stringify(payload):undefined});
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(d.error||`Không xử lý được (HTTP ${r.status}).`);
  return d;
}
function status(){const el=$("#save-state");el.textContent=working?"Đang xử lý…":!item?"Kho riêng tư":dirty?"Có thay đổi chưa lưu":"Đã lưu"; }
function mark(){dirty=true;report=null;status()}
function set(path,v){const pieces=path.split(".");const key=pieces.pop();let obj=current();for(const part of pieces)obj=obj[part];obj[key]=v;}
function scopeEdit(){current().scope_seal="";current().approval="";for(const q of current().questions)q.reviewed=false;}
function unapprove(){current().approval=""}
function rows(){
  return current().sources.flatMap(s=>s.pages.flatMap((p,pi)=>p.text.split(/\r\n|\n|\r/).map((text,i)=>({key:`${s.id}:${pi}:${i+1}`,line:i+1,kind:s.kind,name:s.name,page:p.label,text:text.trim()})).filter(r=>r.text)));
}
const rowName=r=>`${r.name} · ${r.page}, dòng ${r.line}: ${r.text.slice(0,115)}`;
function relevantRefs(cellId,bookOnly=false){
  const p=current(), c=p.cells.find(c=>c.id===cellId), refs=p.scope.find(s=>s.id===c?.scope)?.refs||[];
  return [["","— Chọn đoạn nguồn đã duyệt —"],...rows().filter(r=>refs.includes(r.key)&&(!bookOnly||r.kind==="book")).map(r=>[r.key,rowName(r)])];
}
function saved(d){item=d;dirty=false;status()}
async function save(force=false){
  if(!item||(!dirty&&!force))return;
  const snapshot=structuredClone(current());
  const d=await request(base(),"PUT",{rev:item.rev,project:snapshot});
  saved(d);
}
async function go(key){
  await save();
  if(key==="home"){projects=await request("/api/projects");item=null;}
  if(key==="review"&&item)report=await request(base()+"/check","POST",{});
  if(key==="history"&&item)versions=await request(base()+"/history");
  if(key==="bank"&&item)await bankLoad();
  view=key;render();$("#main").focus();
}
async function open(id){saved(await request("/api/projects/"+id));view="sources";report=null;mediaFilter="";sourceSearch="";render();}
function render(){
  const p=current();
  $("#nav").innerHTML=screens.map(([key,label],i)=>btn(`<span>${String(i+1).padStart(2,"0")}</span> ${label}`,"nav","",
    `data-key="${key}" ${view===key?'aria-current="page"':""}`,!p&&key!=="home")).join("")+
    '<p class="aside">Nguồn → Phạm vi → Ma trận → Đề → Word</p>';
  const top=p?`<div class="bar"><small>${esc(p.title)} · Khối ${esc(p.grade)} · ${esc(p.subject||"Chưa chọn môn")}</small><div class="actions">${btn("Lưu nháp","save")}</div></div>`:"";
  $("#main").innerHTML=top+({home,sources,scope,matrix,questions,review,bank:bankView,history}[view])();
  status();
}
function home(){
  const list=projects.length?projects.map(p=>`<article class="card"><div class="bar"><div><h3>${esc(p.title)}</h3><small>${esc(p.subject)} · Khối ${esc(p.grade)} · ${esc(p.period)}</small></div>
    <span class="badge">${esc(p.archived?"Đã lưu trữ":p.stage)}</span></div>${btn("Mở hồ sơ","open","",`data-id="${p.id}"`)}</article>`).join(""):empty("Chưa có hồ sơ. Thử một bộ mẫu hoặc tạo hồ sơ của bạn.");
  return heading("Không gian làm việc","Xưởng ra đề tiểu học","Đọc tài liệu bạn giao, chốt phạm vi rồi mới lập ma trận và soạn đề.")+panel(`<h2>Hồ sơ mới</h2>
    <form id="create" class="stack"><div class="grid">
    <label class="field">Tên hồ sơ<input name="title" required maxlength="180" placeholder="Ví dụ: Tiếng Việt 3, cuối học kỳ I"></label>
    <label class="field">Khối<select name="grade">${options([1,2,3,4,5].map(x=>[x,"Khối "+x]),3)}</select></label>
    <label class="field">Môn<input name="subject" maxlength="100" placeholder="Tiếng Việt"></label>
    <label class="field">Đợt kiểm tra<input name="period" maxlength="100" placeholder="Cuối học kỳ I"></label></div>
    <div class="actions stack"><button class="primary" type="submit">Tạo hồ sơ</button>${btn("Tạo bộ minh họa","demo")}</div></form>`)+panel("<h2>Hồ sơ đã lưu</h2>"+list);
}
function sources(){
  const p=current();
  const listed=p.sources.map((s,i)=>`<article class="card"><div class="bar"><b>${esc(s.name)}</b><span class="badge">${esc(kinds[s.kind])}</span></div>
    <p><small>${s.pages.length} phần/trang · ${s.pages.reduce((sum,t)=>sum+t.text.length,0)} ký tự</small></p>
    <details><summary>Xem nội dung đã đọc</summary>${s.pages.map(pg=>`<h3>${esc(pg.label)}</h3>${paragraph(pg.text||"Không đọc được chữ ở trang này.")}`).join("")}</details>
    <div class="actions stack">${s.file?download("Tải tệp gốc",base()+"/files/"+s.file):""}${btn("Gỡ khỏi hồ sơ","remove-source","danger",`data-i="${i}"`)}</div></article>`).join("");
  return heading("01 · Nguồn","Tài liệu đầu vào","Khai đúng loại tài liệu để phân biệt nội dung SGK, yêu cầu cần đạt và phạm vi ra đề.")+
  panel(`<div class="grid">${field("Tên hồ sơ","title",{max:180})}${field("Môn","subject",{max:100})}${select("Khối","grade",[1,2,3,4,5].map(x=>[x,"Khối "+x]))}
    ${field("Năm học","year",{placeholder:"2026–2027"})}${field("Đợt","period")}${field("Thời lượng (phút)","duration")}</div>`)+
  panel(`<h2>Thêm nguồn</h2><div class="grid"><label class="field">Loại nguồn<select id="source-kind">${options(Object.entries(kinds),"objective")}</select></label>
    <label class="field">Tên tài liệu / số trang<input id="source-name" maxlength="130" placeholder="Ví dụ: Phạm vi cuối kỳ I, trang 2"></label></div>
    <label class="field stack">Dán nội dung <small>Mỗi dòng là một mục để đối chiếu; giữ nguyên cả đoạn trên một dòng nếu muốn dùng làm ngữ liệu.</small><textarea id="source-text" maxlength="120000"></textarea></label>
    <div class="actions stack">${btn("Thêm văn bản đã dán","paste","primary")}<label class="field">Hoặc tải tệp (tối đa 8 MB)<input id="source-file" type="file" accept=".txt,.md,.csv,.docx,.pdf,.png,.jpg,.jpeg"></label>${btn("Đọc tệp","upload")}</div>
    <small>PDF tối đa 20 trang, trong đó tối đa 4 trang cần nhận dạng ảnh. Kiểm tra lại chữ, hình, bảng và công thức sau khi đọc.</small>`)+
  panel(`<div class="bar"><h2>Tài liệu của đề</h2>${btn("Sang phân tích","nav","primary",'data-key="scope"')}</div>${listed||empty("Chưa nhập tài liệu.")}`);
}
function scope(){
  const p=current(),rs=rows(),eligible=rs.filter(r=>r.kind!=="template");
  const shown=rs.filter(r=>(!mediaFilter||r.kind===mediaFilter)&&(!sourceSearch||rowName(r).toLocaleLowerCase("vi").includes(sourceSearch.toLocaleLowerCase("vi")))).slice(0,150);
  let left=p.scope.map((s,i)=>`<article class="card"><div class="bar"><h3>Mục ${i+1}</h3><span class="badge ${s.status==="pending"?"warn":""}">${s.origin==="quote"?"Trích từ nguồn":"Giáo viên nhập/xác nhận"}</span></div>
    ${field("Nội dung kiểm tra",`scope.${i}.title`,{max:300})}
    ${area("Yêu cầu cần đạt",`scope.${i}.objective`,"Không suy ra YCCĐ nếu chưa có căn cứ")}
    ${select("Quyết định",`scope.${i}.status`,[["pending","Chờ xem"],["keep","Giữ trong phạm vi"],["exclude","Loại khỏi phạm vi"]])}
    ${area("Ghi chú / căn cứ xác nhận hoặc lý do loại",`scope.${i}.note`)}
    <label class="field">Nguồn (có thể chọn nhiều)<select data-bind="scope.${i}.refs" multiple aria-label="Nguồn mục ${i+1}">
    ${eligible.map(r=>`<option value="${esc(r.key)}" ${s.refs.includes(r.key)?"selected":""}>${esc(rowName(r))}</option>`).join("")}</select><small>Trên Windows, giữ Ctrl để thêm hoặc bỏ một dòng nguồn.</small></label>
    ${btn("Gỡ mục","remove-scope","danger",`data-i="${i}"`)}</article>`).join("");
  return heading("02 · Phạm vi","Phân tích và duyệt phạm vi","Máy chỉ tách các dòng của tài liệu phạm vi và YCCĐ; bạn chọn mục vào/ra, ghép nguồn và xác nhận phần thiếu.")+
    panel(`<div class="bar"><span class="badge ${p.scope_seal?"":"warn"}">${p.scope_seal?"Đã chốt phạm vi":"Chưa chốt phạm vi"}</span><div class="actions">
     ${btn("Phân tích đầu vào","analyze")}${btn("Thêm mục thủ công","add-scope")}${btn("Chốt phạm vi","seal","primary")}</div></div>
     ${area("Nội dung không được ra đề (ghi chú chung)","excluded","Để kiểm tra lại bằng mắt khi duyệt câu")}
     ${checkBox("Cho phép ngữ liệu mới, phải ghi nguồn và giáo viên duyệt","settings.fresh")}`)+
    `<div class="split"><div>${left||empty("Chưa có mục. Chọn Phân tích đầu vào hoặc Thêm mục thủ công.")}</div>
    ${panel(`<h2>Đối chiếu nguồn</h2><div class="grid">
      <label class="field">Loại<select id="media-filter">${options([["","Tất cả"],...Object.entries(kinds)],mediaFilter)}</select></label>
      <label class="field">Tìm đoạn<input id="source-search" value="${esc(sourceSearch)}"></label></div>
      <div class="actions stack">${btn("Lọc nguồn","filter-sources")}</div>
      <div class="scroll"><ol class="source-list">${shown.map(r=>`<li><small>${esc(r.name)} · ${esc(r.page)} · dòng ${r.line}</small><br>${esc(r.text)}</li>`).join("")}</ol></div>
      <small>Hiển thị ${shown.length}/${rs.length} dòng nguồn. Dùng bộ lọc để thu hẹp.</small>`)}</div>`;
}
function matrix(){
  const p=current(),s=p.settings;
  const count=p.cells.reduce((t,c)=>t+c.count,0),points=p.cells.reduce((t,c)=>t+c.points,0);
  const scopes=[["","— Chọn mục đã duyệt —"],...p.scope.filter(s=>s.status==="keep").map(s=>[s.id,s.title])];
  return heading("03 · Phân bổ","Ma trận và đặc tả","Mỗi ô có mục phạm vi, mức độ, dạng câu, số lượng và điểm. Bản đặc tả lấy trực tiếp từ ma trận và YCCĐ.")+
    panel(`<div class="grid">${num("Tổng điểm của đề","settings.total",true)}
    ${select("Đếm theo","settings.unit",[["question","Câu lớn (mỗi câu chỉ một ô)"],["part","Từng ý nhỏ"]])}
    <label class="field">Các mức độ, phân cách bằng dấu phẩy<input data-bind="settings.levels" data-unit="list" value="${esc(s.levels.join(", "))}"></label></div>
    <div class="callout stack">Đã phân bổ: <b>${count} mục, ${score(points)}/${score(s.total)} điểm</b>. ${p.scope_seal?"Phạm vi đã chốt.":"Chốt lại phạm vi trước khi xuất nếu đã thay đổi đầu vào hoặc cấu hình."}</div>
    <div class="actions">${btn("Thêm ô ma trận","add-cell","primary")}${btn("Tính lại","recalc")}${btn("Sang soạn đề","nav","",'data-key="questions"')}</div>`)+
    p.cells.map((c,i)=>panel(`<div class="bar"><h2>Ô ${i+1}</h2>${btn("Gỡ ô","remove-cell","danger",`data-i="${i}"`)}</div><div class="grid">
      ${select("Nội dung",`cells.${i}.scope`,scopes)}${select("Mức độ",`cells.${i}.level`,s.levels.map(x=>[x,x]))}
      ${select("Dạng",`cells.${i}.type`,Object.entries(types))}${num("Số lượng",`cells.${i}.count`)}${num("Điểm cả ô",`cells.${i}.points`,true)}</div>`)).join("")+
    panel(`<details><summary>Xem bản đặc tả (xem trước)</summary><div class="table-wrap"><table><thead><tr><th>Nội dung</th><th>YCCĐ</th><th>Mức độ/dạng</th><th>Số lượng/điểm</th></tr></thead><tbody>
    ${p.cells.map(c=>{const s=p.scope.find(s=>s.id===c.scope);return `<tr><td>${esc(s?.title)}</td><td>${esc(s?.objective)}</td><td>${esc(c.level)} / ${esc(types[c.type])}</td><td>${c.count} / ${score(c.points)}</td></tr>`}).join("")}</tbody></table></div></details>`);
}
function cellLabel(c,i){const s=current().scope.find(s=>s.id===c.scope);return `Ô ${i+1} · ${s?.title||"Chưa gắn phạm vi"} · ${c.level} · ${types[c.type]}`;}
function picture(q){
  if(!q.figure||!q.figure.data)return "";
  return `<p class="question-figure"><img src="data:image/png;base64,${esc(q.figure.data)}" alt="${esc(q.figure.alt||"Hình minh họa câu hỏi")}"></p>`;
}
function questions(){
  const p=current(),cs=[["","— Chọn ô —"],...p.cells.map((c,i)=>[c.id,cellLabel(c,i)])];
  return heading("04 · Câu hỏi","Soạn đề và đáp án","Soạn câu theo ô, gắn đoạn nguồn đã duyệt, rồi xác nhận nội dung và đáp án. Đề học sinh không hiện ghi chú nội bộ.")+
  panel(`<div class="grid"><label class="field">Ô cần soạn<select id="question-cell">${options(cs,p.cells[0]?.id||"")}</select></label></div>
  <div class="actions stack">${btn("Soạn câu cho ô này","add-question","primary")}${aiEnabled?btn("Gợi ý câu bằng AI","suggest"): ""}${btn("Lấy câu từ kho","nav","",'data-key="bank"')}${btn("Sang kiểm tra","nav","",'data-key="review"')}</div>
  ${!p.cells.length?'<p class="callout warn">Hãy lập ít nhất một ô ma trận trước.</p>':""}`)+
  (p.questions.length?p.questions.map((q,i)=>panel(`<div class="bar"><h2>Câu ${i+1}</h2><div class="actions">
  <span class="badge ${q.reviewed?"":"warn"}">${q.reviewed?"Đã xác nhận":"Chưa xác nhận"}</span>
  ${btn("↑","move-q","",`aria-label="Đưa câu ${i+1} lên" data-i="${i}" data-dir="-1"`,i===0)}
  ${btn("↓","move-q","",`aria-label="Đưa câu ${i+1} xuống" data-i="${i}" data-dir="1"`,i===p.questions.length-1)}
  ${btn("Gỡ câu","remove-q","danger",`data-i="${i}"`)}</div></div>
  ${q.suggested?`<div class="callout warn">Câu AI đề xuất, cần duyệt. Bằng chứng đề xuất: ${esc(q.evidence)}</div>`:""}
  ${area("Đề bài / lời dẫn",`questions.${i}.stem`)}
  <details class="stack" ${q.figure?"open":""}><summary>Hình minh họa PNG</summary>
    ${picture(q)}
    ${q.figure?field("Mô tả hình",`questions.${i}.figure.alt`,{max:180}):""}
    <label class="field">Chọn ảnh PNG (tối đa 450 KB)<input id="question-figure-${i}" type="file" accept="image/png,.png"></label>
    <div class="actions">${btn(q.figure?"Thay hình":"Gắn hình","figure-add","",`data-i="${i}"`)}
    ${q.figure?btn("Gỡ hình","figure-remove","danger",`data-i="${i}"`):""}</div>
    <small>Hình xuất trong đề Word; đừng ghi đáp án trong mô tả hình.</small>
  </details>
  <details class="stack" ${q.passage?"open":""}><summary>Ngữ liệu (không bắt buộc)</summary>
   ${area("Đoạn đọc / ngữ liệu",`questions.${i}.passage`)}
   ${select("Dòng SGK dùng cho ngữ liệu cũ",`questions.${i}.passage_ref`,relevantRefs(q.units[0].cell,true))}
   ${checkBox("Đây là ngữ liệu mới",`questions.${i}.fresh_passage`)}
   ${field("Nguồn của ngữ liệu mới",`questions.${i}.passage_origin`)}</details>
  ${q.units.map((u,j)=>{const path=`questions.${i}.units.${j}`;return `<div class="unit"><div class="bar"><b>${q.units.length>1?"Ý "+(j+1):"Chi tiết câu"}</b>
  ${btn("Gỡ ý","remove-unit","danger",`data-i="${i}" data-j="${j}"`,q.units.length===1)}</div>
   <div class="grid">${select("Ô ma trận",path+".cell",cs)}${select("Dạng câu",path+".type",Object.entries(types))}${num("Điểm",path+".points",true)}</div>
   ${area("Nội dung ý (bắt buộc nếu có nhiều ý)",path+".text")}
   ${u.type==="mcq"?`<label class="field">Phương án (mỗi phương án một dòng, không cần A/B/C)<textarea data-bind="${path}.options" data-unit="lines">${esc(u.options.join("\n"))}</textarea></label>${field("Chữ cái đáp án",path+".answer",{max:1})}`:
   area("Đáp án và hướng dẫn chấm",path+".answer")}
   ${select("Nguồn đối chiếu câu/ý",path+".ref",relevantRefs(u.cell))}
   </div>`}).join("")}
  <div class="actions stack">${btn("Thêm ý nhỏ","add-unit","",`data-i="${i}"`,q.units.length>=15)}${btn("Xác nhận câu và đáp án","review-q","primary",`data-i="${i}"`)}${q.reviewed?btn("Bỏ xác nhận","unreview-q","",`data-i="${i}"`):""}</div>`)).join(""):empty("Chưa có câu. Chọn một ô rồi soạn câu đầu tiên."));
}
function review(){
 const p=current(),r=report||{errors:[],warnings:[],actual:{},ready:false};
 const links=[["all","Tải cả bộ ZIP"],["matrix","Ma trận"],["spec","Đặc tả"],["exam","Đề học sinh"],["answer","Đáp án và hướng dẫn chấm"]];
 return heading("05 · Duyệt và xuất","Kiểm tra bộ đề","Kiểm tra số lượng, thang điểm, phạm vi và đáp án từ cùng dữ liệu trước khi tải Word.")+
 panel(`<div class="bar"><h2>Kết quả kiểm tra</h2><div class="actions">${btn("Chạy kiểm tra","check")}${btn("Duyệt bộ đề","approve","primary","",!r.ready)}</div></div>
 ${r.ready?'<p class="callout">Không còn lỗi chặn. Hãy xem trước bốn phần rồi duyệt bộ đề.</p>':report?"":'<p class="callout warn">Chạy kiểm tra để cập nhật kết quả.</p>'}
 ${r.errors.length?`<ul>${r.errors.map(([key,s])=>`<li class="error">${esc(s)} ${btn("Đến mục","nav","",`data-key="${key}"`)}</li>`).join("")}</ul>`:""}
 ${r.warnings.length?`<h3>Cảnh báo cần xem</h3><ul>${r.warnings.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`:""}
 <div class="table-wrap"><table><thead><tr><th>Ô</th><th>Số lượng thực tế / cần</th><th>Điểm thực tế / cần</th></tr></thead>
 <tbody>${p.cells.map((c,i)=>`<tr><td>${esc(cellLabel(c,i))}</td><td>${r.actual[c.id]?.count??"—"} / ${c.count}</td><td>${score(r.actual[c.id]?.points)} / ${score(c.points)}</td></tr>`).join("")}</tbody></table></div>`)+
 panel(`<h2>Xem trước đề và đáp án</h2>${p.questions.length?p.questions.map((q,i)=>`<details><summary>Câu ${i+1} · ${esc(q.stem?.slice(0,90)||"Chưa có lời dẫn")}</summary>
 <p>${esc(q.passage||"")}</p>${picture(q)}${q.units.map(u=>`<p>${esc(u.text)} ${esc(u.options?.join(" · "))}</p><p><b>Đáp án:</b> ${esc(u.answer)} · ${score(u.points)} điểm</p>`).join("")}</details>`).join(""):empty("Chưa có câu để xem trước.")}
 ${btn("Xem trước đặc tả và ma trận","nav","",'data-key="matrix"')}`)+
 panel(`<h2>Tải Word</h2><p><small>Bản nháp có nhãn. Bản chính thức chỉ có sau khi duyệt.</small></p>
 <div class="actions">${links.map(([k,l])=>download(l+" (nháp)",base()+"/export/draft/"+k)).join("")}</div>
 ${p.approval?`<div class="actions stack">${links.map(([k,l])=>download(l+" chính thức",base()+"/export/official/"+k,k==="all"?"primary":"")).join("")}</div>`:""}`);
}
async function bankLoad(){
  const list=await request("/api/projects");bank=[];
  for(const record of list.filter(x=>!x.archived).slice(0,45)){
    const p=(await request("/api/projects/"+record.id)).project;
    for(const q of p.questions){if(q.reviewed)bank.push({q,p})}
  }
}
function bankView(){
  const p=current();
  const shown=bank.map((v,i)=>({...v,i})).filter(({q,p})=>!bankFilter||[q.stem,p.subject,q.units.map(u=>p.scope.find(s=>s.id===p.cells.find(c=>c.id===u.cell)?.scope)?.objective||"").join(" "), "khối "+p.grade].join(" ").toLocaleLowerCase("vi").includes(bankFilter.toLocaleLowerCase("vi")));
  return heading("Kho câu hỏi","Dùng lại câu đã xác nhận","Chọn theo môn, khối hoặc từ khóa. Khi lấy vào đề mới, phải gắn lại ô và nguồn, rồi duyệt lại.")+
  panel(`<label class="field">Tìm theo từ khóa / môn / khối<input id="bank-filter" value="${esc(bankFilter)}"></label><div class="actions stack">${btn("Lọc kho","filter-bank")}</div>`)+
  (shown.length?shown.map(({q,p:a,i})=>panel(`<h2>${esc(q.stem||"Câu không có lời dẫn")}</h2><p><small>${esc(a.title)} · ${esc(a.subject)} · Khối ${esc(a.grade)}</small></p>
  ${p.cells.length?btn("Sao chép vào đề hiện tại","copy-q","",`data-i="${i}"`):"<small>Lập ô ma trận trước khi lấy câu.</small>"}`)).join(""):empty("Chưa có câu đã xác nhận phù hợp."));
}
function history(){
  const p=current();
  return heading("Phiên bản","Mẫu và lịch sử duyệt","Bản được duyệt được lưu riêng. Sửa bản làm việc không làm mất hồ sơ đã duyệt.")+
  panel(`<h2>Cấu hình và hồ sơ</h2><p><small>Định dạng Word mặc định. Có thể nhân bản hồ sơ để giữ cách chia mức độ và dạng câu.</small></p>
  <div class="actions">${btn("Mở cấu hình ma trận","nav","",'data-key="matrix"')}${btn("Nhân bản hồ sơ","duplicate")}${btn(p.archived?"Bỏ lưu trữ":"Lưu trữ hồ sơ","archive")}</div>`)+
  panel(`<h2>Các bản đã duyệt</h2>${versions.length?versions.map(v=>`<div class="bar"><span>Bản ${v.rev} · ${esc(new Date(v.created).toLocaleString("vi-VN"))}</span>
  ${download("Tải ZIP của bản này",base()+"/export/"+v.id+"/all")}</div>`).join(""):empty("Chưa có bản duyệt.")}`);
}
function newUnit(cell){
  return {cell:cell?.id||"",type:cell?.type||"essay",text:"",answer:"",points:cell?Math.max(1,Math.floor(cell.points/cell.count)):100,options:[],ref:""};
}
function formInput(e){
  const el=e.target;if(!el.dataset.bind||!item)return;
  const k=el.dataset.bind;
  if(e.type==="input"&&(el.tagName==="SELECT"||el.type==="checkbox"))return;
  let v=el.value;
  if(el.multiple)v=[...el.selectedOptions].map(x=>x.value);
  else if(el.type==="checkbox")v=el.checked;
  else if(el.dataset.unit==="points")v=Math.round(Number(v)*100);
  else if(el.dataset.unit==="int")v=Number(v);
  else if(el.dataset.unit==="list")v=v.split(",").map(x=>x.trim()).filter(Boolean);
  else if(el.dataset.unit==="lines")v=v.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  const previous=value(k);
  if(JSON.stringify(previous)===JSON.stringify(v))return;
  set(k,v);
  if(/^scope\.\d+\.(title|objective)$/.test(k))current().scope[Number(k.split(".")[1])].origin="manual";
  if(k.startsWith("scope.")||["settings.fresh","grade","subject","excluded"].includes(k))scopeEdit();
  else unapprove();
  if(k.startsWith("questions.")){
    const parts=k.split("."),q=current().questions[Number(parts[1])];
    q.reviewed=false;
    if(k.endsWith(".cell")){
      const u=q.units[Number(parts[3])];u.ref="";
      u.type=current().cells.find(c=>c.id===u.cell)?.type||u.type;
      render();
    }else if(k.endsWith(".type")||k.endsWith("fresh_passage"))render();
  }
  if(k.startsWith("cells."))for(const q of current().questions)if(q.units.some(u=>u.cell===current().cells[Number(k.split(".")[1])].id))q.reviewed=false;
  mark();
}
$("#main").addEventListener("input",formInput);
$("#main").addEventListener("change",formInput);
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=""}});
function showSource(s){current().sources.push(s);scopeEdit();mark();render();}
async function action(name,b){
  const p=current(),i=Number(b.dataset.i),j=Number(b.dataset.j);
  switch(name){
    case "nav":return go(b.dataset.key);
    case "open":return open(b.dataset.id);
    case "demo": {const d=await request("/api/projects","POST",{demo:true});saved(d);view="questions";return render();}
    case "save":await save();render();return toast("Đã lưu hồ sơ.");
    case "paste":{
      const text=$("#source-text").value.trim();if(!text)throw new Error("Hãy dán nội dung trước.");
      return showSource({id:uid(),name:$("#source-name").value.trim()||kinds[$("#source-kind").value],kind:$("#source-kind").value,pages:[{label:"Văn bản đã dán",text}]});
    }
    case "upload":{
      const file=$("#source-file").files[0],kind=$("#source-kind").value;
      if(!file)throw new Error("Hãy chọn một tệp.");
      if(file.size>8_000_000)throw new Error("Tệp vượt 8 MB.");
      const fileContents=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=reject;r.readAsDataURL(file)});
      const src=await request(base()+"/upload","POST",{name:file.name,kind,content:fileContents});
      if($("#source-name").value.trim())src.name=$("#source-name").value.trim();
      showSource(src);return toast("Đã đọc tệp. Hãy đối chiếu nội dung.");
    }
    case "remove-source":
      if(!confirm("Gỡ nguồn sẽ mở lại phạm vi và câu cần duyệt. Tiếp tục?"))return;
      p.sources.splice(i,1);scopeEdit();mark();return render();
    case "filter-sources":mediaFilter=$("#media-filter").value;sourceSearch=$("#source-search").value.trim();return render();
    case "analyze":{
      await save();const a=await request(base()+"/analyze","POST",{rev:item.rev});
      const fresh=a.candidates.filter(c=>!current().scope.some(s=>s.origin==="quote"&&s.refs[0]===c.refs[0]));
      if(fresh.length){current().scope.push(...fresh);scopeEdit();mark();}
      render();return toast(fresh.length?`Đã trích ${fresh.length} mục mới. Hãy kiểm tra và quyết định từng mục.`:"Không có mục mới từ nguồn Phạm vi/YCCĐ. Có thể thêm mục thủ công từ SGK.");
    }
    case "add-scope":p.scope.push({id:uid(),title:"",objective:"",refs:[],status:"pending",note:"",origin:"manual"});scopeEdit();mark();return render();
    case "remove-scope":p.scope.splice(i,1);scopeEdit();mark();return render();
    case "seal":await save();saved(await request(base()+"/seal","POST",{rev:item.rev}));render();return toast("Đã chốt phạm vi.");
    case "add-cell":{
      const s=p.scope.find(s=>s.status==="keep");if(!s)throw new Error("Hãy giữ ít nhất một mục phạm vi.");
      p.cells.push({id:uid(),scope:s.id,level:p.settings.levels[0]||"Mức 1",type:"mcq",count:1,points:100});unapprove();mark();return render();
    }
    case "remove-cell":p.cells.splice(i,1);unapprove();mark();return render();
    case "recalc":return render();
    case "suggest":{
      const cell=$("#question-cell").value;if(!cell)throw new Error("Chọn ô ma trận trước.");
      if(!confirm("Gửi YCCĐ, phạm vi và các dòng SGK đã duyệt của ô này tới dịch vụ OpenAI để gợi ý một câu? Không dùng với tài liệu trường không cho phép chia sẻ."))return;
      await save();
      const result=await request(base()+"/suggest","POST",{rev:item.rev,cell,consent:true});
      current().questions.push(result.question);unapprove();mark();render();return toast("Đã thêm câu nháp. Hãy soát nội dung, đáp án và nguồn.");
    }
    case "add-question":{
      const c=p.cells.find(c=>c.id===$("#question-cell").value);if(!c)throw new Error("Chọn ô ma trận trước.");
      p.questions.push({id:uid(),stem:"",passage:"",passage_ref:"",fresh_passage:false,passage_origin:"",reviewed:false,units:[newUnit(c)]});
      mark();unapprove();return render();
    }
    case "add-unit":p.questions[i].units.push(newUnit(p.cells.find(c=>c.id===p.questions[i].units[0].cell)));p.questions[i].reviewed=false;unapprove();mark();return render();
    case "remove-unit":p.questions[i].units.splice(j,1);p.questions[i].reviewed=false;unapprove();mark();return render();
    case "remove-q":p.questions.splice(i,1);unapprove();mark();return render();
    case "move-q":{const k=i+Number(b.dataset.dir);[p.questions[i],p.questions[k]]=[p.questions[k],p.questions[i]];unapprove();mark();return render();}
    case "figure-add":{
      const f=$(`#question-figure-${i}`)?.files[0];
      if(!f||!f.name.toLowerCase().endsWith(".png")||f.size>450000)throw new Error("Chọn ảnh PNG không quá 450 KB.");
      const bytes=new Uint8Array(await f.arrayBuffer());
      if(bytes.length<45||[137,80,78,71,13,10,26,10].some((n,j)=>bytes[j]!==n))throw new Error("Tệp không phải ảnh PNG hợp lệ.");
      const dims=new DataView(bytes.buffer);
      if([dims.getUint32(16),dims.getUint32(20)].some(n=>n<1||n>2600))throw new Error("Ảnh không được vượt 2.600 pixel mỗi chiều.");
      let data="";
      for(let n=0;n<bytes.length;n+=16384)data+=String.fromCharCode(...bytes.subarray(n,n+16384));
      const q=p.questions[i],before=q.figure,oldReviewed=q.reviewed,oldApproval=p.approval;
      q.figure={data:btoa(data),alt:before?.alt||""};q.reviewed=false;unapprove();mark();
      try{await save();}catch(err){q.figure=before;q.reviewed=oldReviewed;p.approval=oldApproval;throw err;}
      render();return toast("Đã gắn hình. Hãy duyệt lại câu hỏi.");
    }
    case "figure-remove":p.questions[i].figure=null;p.questions[i].reviewed=false;unapprove();mark();return render();
    case "review-q":{
      if(p.questions[i].units.some(u=>!u.ref||!u.answer.trim()))throw new Error("Gắn nguồn và nhập đáp án cho các ý trước khi xác nhận.");
      // Save content first; the server only accepts review for unchanged content.
      await save();current().questions[i].reviewed=true;mark();await save();render();return toast("Đã xác nhận câu.");
    }
    case "unreview-q":p.questions[i].reviewed=false;unapprove();mark();return render();
    case "check":await save();report=await request(base()+"/check","POST",{});return render();
    case "approve":await save();saved(await request(base()+"/approve","POST",{rev:item.rev}));render();return toast("Đã duyệt. Có thể tải bộ đề chính thức.");
    case "filter-bank":bankFilter=$("#bank-filter").value.trim();return render();
    case "copy-q":{
      const q=structuredClone(bank[i].q);q.id=uid();q.reviewed=false;q.passage_ref="";
      q.units=q.units.map(u=>({...u,cell:"",ref:""}));p.questions.push(q);unapprove();mark();view="questions";return render();
    }
    case "duplicate":await save();saved(await request(base()+"/duplicate","POST",{}));view="sources";return render();
    case "archive":p.archived=!p.archived;mark();await save();return render();
  }
}
async function run(fn){
  if(working)return;
  working=true;status();const previous=$("#main").inert;$("#main").inert=true;
  try{await fn()}catch(err){toast(err?.message||"Không xử lý được thao tác.",true)}finally{$("#main").inert=previous;working=false;status();}
}
document.addEventListener("click",e=>{const b=e.target.closest("button[data-act]");if(b&&!b.disabled)run(()=>action(b.dataset.act,b));});
document.addEventListener("submit",e=>{if(e.target.id!=="create")return;e.preventDefault();const data=Object.fromEntries(new FormData(e.target));run(async()=>{saved(await request("/api/projects","POST",data));view="sources";render();});});
run(async()=>{[projects,{suggest:aiEnabled}]=await Promise.all([request("/api/projects"),request("/api/settings")]);render();});
