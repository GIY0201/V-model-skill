// SPDX-License-Identifier: MPL-2.0
import {readFileSync, writeFileSync} from 'node:fs'
const read = f => readFileSync('dist/' + f, 'utf8')
const notice=(path)=>readFileSync(path,'utf8').trim()
const astryx=notice('notices/Astryx.txt')
const stylex=notice('notices/StyleX.txt')
const font=notice('node_modules/@astryxdesign/theme-neutral/fonts/figtree.LICENSE.txt')
const licenses=read('THIRD_PARTY_LICENSES.md').split(/^## /m).map((entry,i)=>{
  if(!i)return entry
  const [title,...lines]=entry.split('\n')
  const body=lines.join('\n').trim()||(title.startsWith('@astryxdesign/')?astryx:title.startsWith('@stylexjs/')?stylex:'')
  if(!/copyright/i.test(body)||body.length<500)throw Error('Incomplete license '+title)
  return '## '+title+'\n\n'+body+'\n\n'
}).join('')+'## Figtree · SIL OFL 1.1\n\n'+font+'\n'
if(!font.includes('SIL OPEN FONT LICENSE')||!licenses.includes('@astryxdesign/theme-neutral'))throw Error('Missing font or UI notices')
writeFileSync('../vmodel-skill/assets/THIRD_PARTY_NOTICES.txt',licenses)
const html = read('index.html')
  .replace(/<script type="module"[^>]+src="\.\/([^"]+)"[^>]*><\/script>/, (_,f) =>
    '<script type="module">'+read(f).replaceAll('</script>', '<\\/script>')+'</script>')
  .replace(/<link rel="stylesheet"[^>]+href="\.\/([^"]+)"[^>]*>/, (_,f) =>
    '<style>'+read(f)+'</style>')
  .replace('</body>', () => '<template id="third-party-notices">'+
    licenses.replaceAll('&','&amp;').replaceAll('<','&lt;')+'</template></body>')
if (html.includes('./assets/') || html.split('__VMODEL_SNAPSHOT__').length!==2) throw Error('Unexpected bundle')
writeFileSync('../vmodel-skill/assets/dashboard.html',html)
