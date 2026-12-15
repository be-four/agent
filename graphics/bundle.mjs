import {mkdir,copyFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {dirname,resolve} from 'node:path';
const root=dirname(fileURLToPath(import.meta.url)), out=resolve(root,'../app/src/main/assets/vendor');
await mkdir(out,{recursive:true});
for (const f of ['three.module.js','three.core.js']) {
 try { await copyFile(resolve(root,'node_modules/three/build',f),resolve(out,f)); }
 catch(e){ if(f==='three.module.js'||e.code!=='ENOENT')throw e; }
}
await copyFile(resolve(root,'node_modules/three/LICENSE'),resolve(out,'THREE-LICENSE.txt'));
