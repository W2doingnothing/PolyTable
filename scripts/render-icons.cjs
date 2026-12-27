// Build-only renderer. The six local SVGs are the source of truth for Web and Windows.
const {chromium}=require('playwright')
const fs=require('node:fs')
const path=require('node:path')
const root=path.resolve(__dirname,'..')
const sizes=[16,20,24,32,48,64,128,256]

function ico(frames){
 const header=Buffer.alloc(6+16*frames.length)
 header.writeUInt16LE(1,2)
 header.writeUInt16LE(frames.length,4)
 let offset=header.length
 frames.forEach((png,i)=>{
  const at=6+16*i
  header[at]=header[at+1]=sizes[i]%256
  header.writeUInt16LE(1,at+4)
  header.writeUInt16LE(32,at+6)
  header.writeUInt32LE(png.length,at+8)
  header.writeUInt32LE(offset,at+12)
  offset+=png.length
 })
 return Buffer.concat([header,...frames])
}
async function render(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
  const page=await browser.newPage()
  const folder=path.join(root,'.runtime')
  fs.mkdirSync(folder,{recursive:true})
  for(const code of 'ABCDEF'){
   const svg=fs.readFileSync(path.join(root,'web','logo-'+code+'.svg'))
   const frames=await page.evaluate(async ([src,sizes])=>{
    const img=new Image()
    img.src=src
    await img.decode()
    return sizes.map(n=>{
     const canvas=document.createElement('canvas')
     canvas.width=canvas.height=n
     const ctx=canvas.getContext('2d')
     ctx.drawImage(img,0,0,n,n)
     return canvas.toDataURL('image/png').split(',')[1]
    })
   },['data:image/svg+xml;base64,'+svg.toString('base64'),sizes])
   fs.writeFileSync(path.join(folder,'PolyTable-'+code+'.ico'),ico(frames.map(s=>Buffer.from(s,'base64'))))
  }
 }finally{await browser.close()}
}
render().catch(err=>{console.error(err);process.exitCode=1})
