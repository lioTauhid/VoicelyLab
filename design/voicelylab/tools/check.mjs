// Writes project/tokens.css from tokens.json and checks every text pair named in the usage notes.
import fs from 'fs';
const d=new URL('../project/',import.meta.url),t=JSON.parse(fs.readFileSync(new URL('tokens.json',d)));
const th=t.color.themes.map(x=>x.id),v=(x,i)=>typeof x.value==='string'?x.value:x.value[i]??x.value[th[0]];
let css='/* VoicelyLab design system — generated from tokens.json */\n';
th.forEach((id,i)=>{css+=`${i?'':':root, '}[data-theme="${id}"] {\n${[...t.color.tokens,...t.shadow.tokens].map(x=>`  --${x.name}: ${v(x,id)};`).join('\n')}\n}\n`});
css+=`:root {\n${[...t.spacing.tokens,...t.radius.tokens].map(x=>`  --${x.name}: ${x.value};`).join('\n')}\n  --font-sans: ${t.type.families.sans};\n}\n`;
for(const g of t.type.groups)for(const s of g.styles)css+=`.${s.name} { font-family: var(--font-${g.family}); font-size: ${s.fontSize}; line-height: ${s.lineHeight}; font-weight: ${s.fontWeight};${s.letterSpacing?` letter-spacing: ${s.letterSpacing};`:''} }\n`;
fs.writeFileSync(new URL('tokens.css',d),css);
const L=h=>{const c=[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255).map(x=>x<=.03928?x/12.92:((x+.055)/1.055)**2.4);return .2126*c[0]+.7152*c[1]+.0722*c[2]};
const C=(a,b)=>{const[x,y]=[L(a),L(b)].sort((p,q)=>q-p);return(x+.05)/(y+.05)};
const all=['canvas','surface','raised','stage','primary-soft'],P=[['ink',[...all,'thumb'],4.5],['ink-muted',all,4.5],['primary-text',all,4.5],['on-primary',['primary','primary-hover'],4.5],['on-record',['record'],4.5],['record',['canvas','surface'],4.5],['warning',all,4.5],['danger',['canvas','surface','raised'],4.5],['speaker-2',['canvas','surface','raised','primary-soft'],4.5],['line-strong',['canvas','surface'],3],['wave-source',['canvas','surface','stage'],3],['wave-clone',['canvas','surface','stage'],3],['focus-ring',all,3]];
let bad=0;for(const id of th){const g=n=>v(t.color.tokens.find(x=>x.name===n),id);for(const[a,bs,m]of P)for(const b of bs){const c=C(g(a),g(b));if(c<m){bad++;console.log('LOW',id,a,'on',b,c.toFixed(2))}}}
console.log(bad?bad+' pairs fail':'all pairs pass');
