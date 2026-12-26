const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let Panel;
vm.runInNewContext(fs.readFileSync('custom_components/ugso_rf_manager/panel.js', 'utf8'), {
  HTMLElement: class { attachShadow() {} },
  customElements: { get: () => undefined, define: (_, value) => { Panel = value; } },
  console, Map, Set, JSON, Date,
});
const panel = new Panel();
const first = {source_id:'one',topic:'rf/a',code:'001ABC',received_at:'2026-12-26T14:00:00Z'};
const second = {...first,code:'002ABC'};
const key = p => panel.packetKey(p);
panel.deviceForm = value => { panel.single = value; };
panel.contactForm = value => { panel.contact = value; };
panel.selectedCodes.set(key(first),first);
panel.takeSelection();
assert.equal(panel.single.codes[0], '001ABC');
panel.selectedCodes.set(key(second),second);
panel.takeSelection();
assert.equal(panel.contact.kind, 'contact');
assert.deepEqual([...panel.contact.codes], ['001ABC','002ABC']);
panel.selectedCodes.clear();
panel.selectedCodes.set(key(first),first);
panel.selectedCodes.set(key({...second,source_id:'two'}),{...second,source_id:'two'});
assert.throws(() => panel.takeSelection(), /selben Quelle/);
panel.selectedCodes.clear();
panel.selectedCodes.set(key(first),first);
panel.selectedCodes.set(key({...second,topic:'rf/b'}),{...second,topic:'rf/b'});
assert.throws(() => panel.takeSelection(), /selben Topic/);
panel.selectedCodes.set('third',{...first,code:'003ABC'});
assert.throws(() => panel.takeSelection(), /genau zwei/);
// Polling reuses the identity of a code, regardless of timestamp and order.
assert.equal(key(first),key({...first,received_at:'2026-12-26T14:01:00Z'}));
assert.notEqual(key(first),key({...first,source_id:'two'}));
assert.notEqual(key(first),key({...first,topic:'rf/b'}));
const node = () => ({children:[],style:{},append(...children){this.children.push(...children);},replaceChildren(){this.children=[];},setAttribute(){}});
const recent=node();panel.shadowRoot={querySelector:()=>recent};
panel.el=node;panel.button=(text,fn)=>({...node(),text,onclick:fn});
panel.state={sources:[],recent:[first,{...first},second]};
panel.selectedCodes.clear();panel.selectedCodes.set(key(first),first);
panel.renderRecent();
assert.equal(recent.children.at(-1).children.length,3); // heading + two distinct codes
assert.equal(panel.selectedCodes.size,1);
panel.state.recent=[];panel.renderRecent();assert.equal(panel.selectedCodes.size,0);
let message='Verbindung unterbrochen; erneuter Versuch folgt.';
panel.shadowRoot={querySelector:()=>({textContent:message})};
panel.notice=value=>{message=value;};panel.connectionRestored();
assert.equal(message,'Verbindung wiederhergestellt.');
message='Speichern fehlgeschlagen';panel.connectionRestored();
assert.equal(message,'Speichern fehlgeschlagen');
const receiversPanel=new Panel();
receiversPanel.el=(tag,text)=>({...node(),tag,text});
receiversPanel.field=(form,label,value)=>{const input={...node(),tag:'input',type:'text',value};form.append(input);return input;};
receiversPanel.state={sources:[{id:'one',name:'One',topic:'rf/a'},{id:'two',name:'Two',topic:'rf/b'},{id:'three',name:'Three',topic:'rf/c'}]};
const form=node();const read=receiversPanel.receiverFields(form,{source_id:'one'});
assert.equal(read().multi_source,false);assert.equal(read().receivers.length,0);
const enabled=form.children[0].children[0];enabled.checked=true;enabled.onchange();
const box=form.children[1];assert.equal(box.hidden,false);
const twoLabel=box.children.find(n=>n.tag==='label'&&n.text.endsWith('Two'));
assert.ok(twoLabel);twoLabel.children[0].checked=true;twoLabel.children[0].onchange();
assert.equal(read().receivers.length,1);assert.equal(read().receivers[0].source_id,'two');
assert.equal(read().receivers[0].topic,'rf/b');
assert.equal(box.children.some(n=>n.tag==='label'&&n.text.endsWith('One')),false);
enabled.checked=false;enabled.onchange();assert.equal(read().receivers.length,0);
console.log('Panel tests passed: single/pair selection, scope checks, stable polling, deduplication and reset.');
