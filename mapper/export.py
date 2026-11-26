"""Portable graph exports: JSON, Graphviz DOT and self-contained SVG overview."""
from __future__ import annotations
import html
import json
from collections import defaultdict
from pathlib import Path


def write_outputs(result: dict, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'architecture.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    (destination / 'sql_analysis.json').write_text(json.dumps(result.get('sql_analysis',{}), indent=2, ensure_ascii=False),encoding='utf-8')
    (destination / 'function_references.json').write_text(json.dumps(result.get('function_references',{}), indent=2, ensure_ascii=False),encoding='utf-8')
    graph = result['graph']
    kinds = defaultdict(list)
    for n in graph['nodes']:
        kinds[n['kind']].append(n)
    lines = ['digraph architecture {', '  rankdir=LR;', '  graph [overlap=false, splines=true];', '  node [shape=box, style=rounded];']
    for node in graph['nodes']:
        label = json.dumps(node['kind'] + '\n' + node['label'], ensure_ascii=False)[1:-1]
        lines.append(f'  "{node["id"]}" [label="{label}"];')
    for edge in graph['edges']:
        label = edge['relationship'].replace('"', '')
        lines.append(f'  "{edge["source"]}" -> "{edge["target"]}" [label="{label}"];')
    lines.append('}')
    (destination / 'architecture.dot').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (destination / 'architecture.html').write_text(make_html(result), encoding='utf-8')
    (destination / 'options.md').write_text(make_options(result), encoding='utf-8')


def make_options(result: dict) -> str:
    out = ['# Migration option assessment', '', f'Project: `{result["project"]}`', '',
           '**These are architecture-fit suggestions, not automated conversion promises.**', '',
           '| Target | Assessment | Implementation |', '|---|---|---|']
    for x in result['migration_options']:
        out.append(f'| {x["target"]} | {x.get("reason", "Not evaluated")} | {x["status"]} |')
    out.extend(['', '## Scanner limitations', ''])
    out.extend('- ' + x for x in result['limitations'])
    out.extend(['', '## Findings', ''])
    out.extend(f'- **{x["severity"]}** `{x["code"]}`: {x["description"]}' for x in result['graph']['findings'])
    if not result['graph']['findings']: out.append('No findings from supported static checks; this does not prove safety.')
    return '\n'.join(out) + '\n'


def make_html(result: dict) -> str:
    """Self-contained searchable architecture inventory with evidence and edge inspection."""
    payload = json.dumps(result, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Application Architecture Map</title>
<style>body{margin:0;background:#0c1020;color:#ecf0fb;font:15px system-ui,Segoe UI,sans-serif}header{padding:24px 32px;border-bottom:1px solid #343d57;background:#151b2f}h1{margin:0 0 8px;font-size:26px}small,.muted{color:#b0bdd5}.layout{display:grid;grid-template-columns:minmax(290px,35%) 1fr;min-height:75vh}aside{border-right:1px solid #343d57;padding:20px;overflow:auto;max-height:80vh}main{padding:24px;overflow:auto}input,select{background:#192139;border:1px solid #4b5877;color:#fff;border-radius:8px;padding:11px;width:100%;box-sizing:border-box;margin:6px 0 12px}button{background:#1b2540;color:#e9effb;border:1px solid #435172;padding:12px;text-align:left;border-radius:8px;width:100%;cursor:pointer;margin:3px 0}button:hover,button:focus{background:#303e65}.tag{display:inline-block;border-radius:30px;background:#34385b;padding:4px 9px;color:#e3e8fa;font-size:12px;margin:3px}.card{background:#151c31;border:1px solid #354160;border-radius:12px;padding:18px;margin:14px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0c1020;padding:12px;border-radius:8px}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #34405b;text-align:left;padding:9px}a{color:#b4c4ff}@media(max-width:750px){.layout{grid-template-columns:1fr}aside{max-height:45vh;border-right:none;border-bottom:1px solid #343d57}}</style></head><body>
<header><h1>Application Architecture Map</h1><div id="overview" class="muted"></div></header><div class="layout"><aside><label>Search nodes<input id="q" placeholder="File, component, table, framework..." aria-label="Search nodes"></label><label>Node type<select id="kind" aria-label="Node type"></select></label><div id="listing"></div></aside><main><h2 id="selected">Select a node</h2><div id="details" class="card">The mapper links discovered components and references, with evidence and confidence levels.</div><div class="card"><h2>Migration options</h2><div id="options"></div></div><div class="card"><h2>Findings</h2><div id="findings"></div></div></main></div>
<script id="map-data" type="application/json">''' + payload + '''</script><script>
const d=JSON.parse(document.getElementById('map-data').textContent),nodes=d.graph.nodes,edges=d.graph.edges;
const byId=new Map(nodes.map(n=>[n.id,n]));
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
document.getElementById('overview').textContent=`${esc(d.project)} · ${d.summary.scanned_files} files · ${nodes.length} nodes · ${edges.length} edges · read-only static scan`;
const kind=document.getElementById('kind'),q=document.getElementById('q'),list=document.getElementById('listing');
kind.innerHTML='<option value="">All node types</option>'+[...new Set(nodes.map(n=>n.kind))].sort().map(k=>`<option>${esc(k)}</option>`).join('');
function show(id){const n=byId.get(id);if(!n)return;document.getElementById('selected').textContent=n.label;const outgoing=edges.filter(e=>e.source===id||e.target===id);document.getElementById('details').innerHTML=`<div><span class="tag">${esc(n.kind)}</span></div><h3>Attributes</h3><pre>${esc(JSON.stringify(n.attributes,null,2))}</pre><h3>Evidence</h3>${n.evidence.length?n.evidence.map(e=>`<pre>${esc(e.path)}:${esc(e.line)} — ${esc(e.excerpt)}</pre>`).join(''):'<p class="muted">No direct evidence (inferred/structural node).</p>'}<h3>Relationships (${outgoing.length})</h3>`+outgoing.map(e=>`<button data-node="${esc(e.source===id?e.target:e.source)}">${esc(e.source===id?'→':'←')} ${esc(e.relationship)} · ${esc(byId.get(e.source===id?e.target:e.source)?.label)} (${esc(e.confidence)})</button>`).join('');document.querySelectorAll('#details button[data-node]').forEach(b=>b.onclick=()=>show(b.dataset.node));}
function render(){const search=q.value.toLowerCase().trim(),type=kind.value;let hits=nodes.filter(n=>(!type||n.kind===type)&&(!search||(n.label+' '+n.kind).toLowerCase().includes(search))).slice(0,500);list.innerHTML=`<p class="muted">Showing ${hits.length} of ${nodes.length} nodes</p>`+hits.map(n=>`<button data-node="${esc(n.id)}"><span class="tag">${esc(n.kind)}</span> ${esc(n.label)}</button>`).join('');list.querySelectorAll('button').forEach(b=>b.onclick=()=>show(b.dataset.node));}
q.addEventListener('input',render);kind.addEventListener('change',render);render();
document.getElementById('options').innerHTML='<table><tr><th>Target</th><th>Assessment</th><th>Status</th></tr>'+d.migration_options.map(o=>`<tr><td>${esc(o.target)}</td><td>${esc(o.reason)}</td><td>${esc(o.status)}</td></tr>`).join('')+'</table><p class="muted">Targets are unranked; feasibility rules and migration engines are not implemented.</p>';
document.getElementById('findings').innerHTML=d.graph.findings.map(f=>`<p><span class="tag">${esc(f.severity)}</span> ${esc(f.code)}: ${esc(f.description)} ${f.evidence?esc(f.evidence.path+':'+f.evidence.line):''}</p>`).join('')||'<p>No static findings (not a verification of correctness).</p>';
</script></body></html>'''
