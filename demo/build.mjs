import { mkdirSync, copyFileSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
rmSync('public',{recursive:true,force:true});
mkdirSync('public/static',{recursive:true});
for(const f of ['app.js','style.css','theme.js'])copyFileSync('app/static/'+f,'public/static/'+f);
copyFileSync('demo/api.js','public/static/demo.js');
copyFileSync('demo/demo.css','public/static/demo.css');
const tar=execFileSync('npm',['pack','alpinejs@3.14.9','--silent'],{encoding:'utf8'}).trim().split('\n').at(-1);
writeFileSync('public/static/alpine.min.js',execFileSync('tar',['-xOf',tar,'package/dist/cdn.min.js']));
rmSync(tar);
const html=readFileSync('app/static/index.html','utf8')
  .replace('<script defer src="/static/app.js">','<link rel="stylesheet" href="/static/demo.css"><script defer src="/static/demo.js"></script><script defer src="/static/app.js">')
  .replace('</header>','</header><aside class="demo-strip"><span>DEMO · datos guardados en este navegador</span><button type="button" onclick="resetMealioDemo()">Restablecer</button></aside>');
writeFileSync('public/index.html',html);
