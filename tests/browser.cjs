/* Run with Node.js and Playwright. Self-starts an isolated server. */
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const fs=require("node:fs/promises");
const os=require("node:os");
const path=require("node:path");
const {chromium}=require("playwright");
const label=(page,s)=>page.getByRole("button",{name:s,exact:true});
async function click(page,s){await label(page,s).click();}
async function test(){
 const data=await fs.mkdtemp(path.join(os.tmpdir(),"dethi-e2e-"));
 const server=spawn(process.env.PYTHON||"python3",["app.py","--port","0","--data",data],{
   shell:false,env:{...process.env,APP_HOST:"127.0.0.1",APP_PASSWORD:"",OPENAI_API_KEY:"",OPENAI_MODEL:""}});
 let browser, page;
 try{
  const url=await new Promise((resolve,reject)=>{
   server.stdout.on("data",s=>{const m=String(s).match(/http:\/\/127\.0\.0\.1:\d+/);if(m)resolve(m[0]);});
   server.stderr.on("data",s=>process.stderr.write(s));server.on("error",reject);
   server.once("exit",n=>reject(new Error("server exited: "+n)));
  });
  browser=await chromium.launch({headless:true,
     ...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{}),args:["--no-sandbox","--disable-dev-shm-usage"]});
  page=await browser.newPage();page.setDefaultTimeout(9000);const jsErrors=[];
  page.on("pageerror",e=>jsErrors.push(e.message));
  await page.goto(url);await page.getByRole("heading",{name:"Xưởng ra đề tiểu học"}).waitFor();
  await page.getByLabel("Tên hồ sơ").fill("Kiểm tra trình duyệt");
  await page.getByLabel("Môn",{exact:true}).fill("Tiếng Việt");
  await click(page,"Tạo hồ sơ");
  await page.getByRole("heading",{name:"Tài liệu đầu vào"}).waitFor();
  await page.locator("#source-kind").selectOption("objective");
  await page.locator("#source-name").fill("YCCĐ thử");
  await page.locator("#source-text").fill("Tìm chi tiết nêu trực tiếp trong đoạn đọc.");
  await click(page,"Thêm văn bản đã dán");
  await page.locator("#source-kind").selectOption("book");
  await page.locator("#source-file").setInputFiles({name:"doan-doc.txt",mimeType:"text/plain",buffer:Buffer.from("Mai tưới cây sau giờ học.")});
  await click(page,"Đọc tệp");
  await page.getByText("doan-doc.txt",{exact:true}).waitFor();
  await click(page,"Sang phân tích");
  await click(page,"Phân tích đầu vào");
  await page.getByLabel("Quyết định",{exact:true}).selectOption("keep");
  const sourceOptions=await page.getByLabel("Nguồn mục 1").locator("option").all();
  const sourceIds=await Promise.all(sourceOptions.map(x=>x.getAttribute("value")));
  const book=sourceIds[1];
  await page.getByLabel("Nguồn mục 1").selectOption(sourceIds);
  await click(page,"Chốt phạm vi");
  await page.getByText("Đã chốt phạm vi",{exact:true}).first().waitFor();
  await page.locator('nav button[data-key="matrix"]').click();
  await click(page,"Thêm ô ma trận");
  await page.getByLabel("Tổng điểm của đề").fill("1");
  await click(page,"Tính lại");
  await page.locator('nav button[data-key="scope"]').click();
  await click(page,"Chốt phạm vi");
  await page.getByText("Đã chốt phạm vi",{exact:true}).first().waitFor();
  await page.locator('nav button[data-key="questions"]').click();
  await click(page,"Soạn câu cho ô này");
  await page.getByLabel("Đề bài / lời dẫn").fill("Sau giờ học Mai làm gì?");
  await page.getByLabel("Phương án (mỗi phương án một dòng, không cần A/B/C)").fill("Tưới cây\nĐọc sách");
  await page.getByLabel("Chữ cái đáp án").fill("A");
  await page.getByLabel("Nguồn đối chiếu câu/ý").selectOption(book);
  await page.getByText("Hình minh họa PNG",{exact:true}).click();
  await page.getByLabel("Chọn ảnh PNG (tối đa 450 KB)").setInputFiles({name:"example.png",mimeType:"image/png",buffer:Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC","base64")});
  await click(page,"Gắn hình");
  await page.getByRole("img",{name:"Hình minh họa câu hỏi"}).waitFor();
  await page.getByLabel("Mô tả hình").fill("Hình minh họa kiểm thử");
  await page.getByRole("img",{name:"Hình minh họa câu hỏi"}).waitFor();

  await click(page,"Xác nhận câu và đáp án");
  await page.getByText("Đã xác nhận",{exact:true}).waitFor();
  await click(page,"Sang kiểm tra");
  await page.getByText("Không còn lỗi chặn.",{exact:false}).waitFor();
  await page.getByText("Câu 1 · Sau giờ học Mai làm gì?",{exact:true}).click();
  await page.getByRole("img",{name:"Hình minh họa kiểm thử"}).waitFor();
  await click(page,"Duyệt bộ đề");
  const dl=page.waitForEvent("download");
  await page.getByRole("link",{name:"Tải cả bộ ZIP chính thức",exact:true}).click();
  const dlFile=await dl;
  assert.equal(dlFile.suggestedFilename(),"bo-de.zip");
  await dlFile.saveAs(path.join(data,"bo-de.zip"));
  assert.deepEqual([...(await fs.readFile(path.join(data,"bo-de.zip"))).subarray(0,2)],[80,75]);
  await page.locator('nav button[data-key="questions"]').click();
  await page.getByLabel("Đề bài / lời dẫn").fill("Câu đã thay đổi");
  await click(page,"Sang kiểm tra");
  await page.getByText("Câu 1 chưa được giáo viên xác nhận nguồn và đáp án.",{exact:false}).waitFor();
  assert.equal(await page.getByRole("link",{name:"Tải cả bộ ZIP chính thức"}).count(),0);
  await page.locator('nav button[data-key="history"]').click();
  await page.getByRole("link",{name:"Tải ZIP của bản này"}).waitFor();
  assert.deepEqual(jsErrors,[]);
  console.log("Chromium: tạo hồ sơ → tải TXT → phân tích → chốt nguồn → ma trận → duyệt câu → xuất ZIP → sửa và giữ lịch sử: PASS");
 }catch(e){
  if(page&&!page.isClosed())console.error((await page.locator("body").innerText()).slice(0,3500));
  throw e;
 }finally{
  if(browser)await browser.close();
  server.kill();
  await fs.rm(data,{recursive:true,force:true});
 }
}
test().catch(e=>{console.error(e);process.exitCode=1;});
