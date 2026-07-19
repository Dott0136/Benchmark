#!/usr/bin/env python3
"""Generate a self-contained interactive HTML knowledge graph visualization."""

import json, os

BASE = os.path.dirname(os.path.abspath(__file__))

# Load KG data
entities = json.load(open(f"{BASE}/global_entities_v3.json"))
relations = json.load(open(f"{BASE}/global_relations_v3.json"))
concepts = json.load(open(f"{BASE}/global_concepts_v3.json"))
attributes = json.load(open(f"{BASE}/global_attributes_v3.json"))
comparisons = json.load(open(f"{BASE}/global_comparisons_v3.json"))

# Load D3
d3_js = open("/tmp/d3_test.js").read()

# Build node set and edge set
nodes = {}   # id -> node
edges = []   # list of {source, target, type}

# Entity types from data
type_set = set()
for e in entities:
    t = e.get('type', '未知')
    type_set.add(t)

# Entity nodes
for e in entities:
    nid = e['name']
    if nid not in nodes:
        nodes[nid] = {
            'id': nid,
            'label': nid[:40],
            'type': e.get('type', '未知'),
            'group': 'entity',
            'doc': e.get('source_doc', ''),
            'chunk': str(e.get('source_chunk', '')),
        }

# Concept nodes
concept_type = '概念'
type_set.add(concept_type)
for c in concepts:
    nid = c['term']
    if nid not in nodes:
        nodes[nid] = {
            'id': nid,
            'label': nid[:40],
            'type': concept_type,
            'group': 'concept',
            'doc': c.get('source_doc', ''),
            'chunk': str(c.get('source_chunk', '')),
            'definition': c.get('definition', '')[:200],
        }
    # Link concepts to related entities
    for re_ent in c.get('related_entities', []):
        if re_ent in nodes:
            edges.append({'source': nid, 'target': re_ent, 'type': 'related_to'})

type_set.add('属性')
# Attribute nodes & edges
attr_count = 0
for a in attributes:
    eid = a.get('entity_name', '')
    attr_name = a.get('attribute_name', '')
    attr_val = str(a.get('value', ''))
    if eid and attr_name:
        aid = f"{eid}::{attr_name}"
        if aid not in nodes:
            nodes[aid] = {
                'id': aid,
                'label': f"{attr_name}: {attr_val}"[:40],
                'type': '属性',
                'group': 'attribute',
                'doc': a.get('source_doc', ''),
                'chunk': str(a.get('source_chunk', '')),
            }
            attr_count += 1
        if eid in nodes:
            edges.append({'source': eid, 'target': aid, 'type': 'has_attribute'})

print(f"Attributes: {attr_count} nodes added")

# Relation edges
relation_types = set()
for r in relations:
    h = r.get('head', '')
    t = r.get('tail', '')
    rt = r.get('type', 'unknown')
    relation_types.add(rt)
    # Ensure both endpoints exist as nodes (create if needed)
    for endpoint in [h, t]:
        if endpoint and endpoint not in nodes:
            nodes[endpoint] = {
                'id': endpoint,
                'label': endpoint[:40],
                'type': '引用',
                'group': 'reference',
                'doc': r.get('source_doc', ''),
                'chunk': str(r.get('source_chunk', '')),
            }
    if h and t:
        edges.append({'source': h, 'target': t, 'type': rt})

print(f"Total nodes: {len(nodes)}, Total edges: {len(edges)}")
print(f"Entity types: {sorted(type_set)}")
print(f"Relation types: {sorted(relation_types)}")

# Deduplicate edges (same source, target, type)
edge_set = set()
unique_edges = []
for e in edges:
    key = (e['source'], e['target'], e['type'])
    if key not in edge_set:
        edge_set.add(key)
        unique_edges.append(e)
edges = unique_edges
print(f"Unique edges: {len(edges)}")

# Write HTML
node_list = list(nodes.values())
node_json = json.dumps(node_list, ensure_ascii=False)
edge_json = json.dumps(edges, ensure_ascii=False)
type_json = json.dumps(sorted(type_set), ensure_ascii=False)
rel_json = json.dumps(sorted(relation_types), ensure_ascii=False)

html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MSH Insurance Knowledge Graph</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif; background: #0d1117; color: #c9d1d9; overflow: hidden; }}
svg {{ width: 100vw; height: 100vh; }}
#controls {{ position: fixed; top: 12px; left: 12px; z-index: 10; display: flex; gap: 8px; align-items: flex-start; }}
#search {{ padding: 8px 14px; width: 300px; border: 1px solid #30363d; border-radius: 8px; background: #161b22; color: #c9d1d9; font-size: 14px; outline: none; }}
#search:focus {{ border-color: #58a6ff; box-shadow: 0 0 0 2px rgba(88,166,255,0.2); }}
#typeFilter {{ padding: 8px 12px; border: 1px solid #30363d; border-radius: 8px; background: #161b22; color: #c9d1d9; font-size: 13px; outline: none; cursor: pointer; }}
#typeFilter:focus {{ border-color: #58a6ff; }}
#relationFilter {{ padding: 8px 12px; border: 1px solid #30363d; border-radius: 8px; background: #161b22; color: #c9d1d9; font-size: 13px; outline: none; cursor: pointer; max-width: 160px; }}
#relationFilter:focus {{ border-color: #58a6ff; }}
#resetBtn {{ padding: 8px 16px; border: 1px solid #30363d; border-radius: 8px; background: #21262d; color: #c9d1d9; font-size: 13px; cursor: pointer; outline: none; }}
#resetBtn:hover {{ border-color: #58a6ff; background: #30363d; }}
#legend {{ position: fixed; top: 12px; right: 12px; z-index: 10; background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 16px 20px; font-size: 12px; max-height: 80vh; overflow-y: auto; min-width: 200px; }}
#legend h3 {{ margin-bottom: 12px; font-size: 14px; color: #58a6ff; font-weight: 600; }}
.legend-section {{ margin-bottom: 12px; }}
.legend-section h4 {{ font-size: 12px; color: #8b949e; margin-bottom: 5px; text-transform: uppercase; letter-spacing: 0.5px; }}
.legend-item {{ display: flex; align-items: center; gap: 8px; margin: 3px 0; cursor: pointer; padding: 2px 4px; border-radius: 4px; }}
.legend-item:hover {{ background: #21262d; }}
.legend-dot {{ width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }}
.legend-line {{ width: 20px; height: 2.5px; flex-shrink: 0; border-radius: 2px; }}
.legend-label {{ color: #c9d1d9; }}
#tooltip {{ position: fixed; pointer-events: none; z-index: 100; background: #161b22e8; border: 1px solid #30363d; border-radius: 10px; padding: 12px 16px; font-size: 12px; max-width: 380px; display: none; box-shadow: 0 8px 24px rgba(0,0,0,0.6); backdrop-filter: blur(8px); }}
#tooltip .tt-title {{ font-weight: 700; color: #58a6ff; margin-bottom: 6px; font-size: 14px; word-break: break-all; }}
#tooltip .tt-row {{ display: flex; gap: 8px; margin: 3px 0; }}
#tooltip .tt-label {{ color: #8b949e; min-width: 50px; flex-shrink: 0; }}
#tooltip .tt-val {{ color: #e6edf3; word-break: break-all; }}
#stats {{ position: fixed; bottom: 12px; left: 12px; z-index: 10; font-size: 11px; color: #8b949e; background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 8px 14px; }}
#stats b {{ color: #58a6ff; }}
.link {{ stroke-opacity: 0.10; transition: stroke-opacity 0.2s; }}
.link:hover {{ stroke-opacity: 0.7; }}
.link.highlighted {{ stroke-opacity: 0.8; }}
.link.dimmed {{ stroke-opacity: 0.015; }}
.node {{ cursor: pointer; transition: opacity 0.2s; }}
.node:hover {{ filter: brightness(1.4); }}
.node.highlighted {{ filter: brightness(1.3) drop-shadow(0 0 6px currentColor); }}
.node.dimmed {{ opacity: 0.06; }}
.label {{ font-size: 9px; pointer-events: none; fill: #8b949e; text-anchor: middle; }}
.label.visible {{ fill: #c9d1d9; font-weight: 500; font-size: 10px; }}
</style>
</head>
<body>
<svg id="graph"></svg>
<div id="controls">
  <input id="search" type="text" placeholder="搜索实体或概念... (回车高亮)">
  <select id="typeFilter"><option value="all">全部类型</option></select>
  <select id="relationFilter"><option value="all">全部关系</option></select>
  <button id="resetBtn">重置</button>
</div>
<div id="legend"><h3>图例</h3><div id="legend-nodes"></div><div id="legend-edges"></div></div>
<div id="tooltip"></div>
<div id="stats">实体: <b>{len(entities)}</b> &nbsp; 概念: <b>{len(concepts)}</b> &nbsp; 关系: <b>{len(edges)}</b> &nbsp; 属性: <b>{attr_count}</b> &nbsp; 总节点: <b id="visible-nodes">{len(node_list)}</b></div>

<script>
// === D3.js embedded ===
{d3_js}
// === END D3 ===

const ALL_NODES = {node_json};
const ALL_EDGES = {edge_json};
const ENTITY_TYPES = {type_json}.sort();
const RELATION_TYPES = {rel_json}.sort();

// Color palettes
const TYPE_COLORS = {{}};
const HUE_STEP = 360 / Math.max(ENTITY_TYPES.length, 1);
ENTITY_TYPES.forEach((t, i) => {{
  const hue = (i * HUE_STEP) % 360;
  TYPE_COLORS[t] = d3.hsl(hue, 0.7, 0.55).toString();
}});

const REL_COLORS = {{}};
const REL_HUES = [0, 30, 60, 120, 180, 210, 270, 300, 330, 45, 150, 240];
RELATION_TYPES.forEach((t, i) => {{
  REL_COLORS[t] = d3.hsl(REL_HUES[i % REL_HUES.length], 0.5, 0.6).toString();
}});

// Build node lookup
const nodeMap = new Map();
ALL_NODES.forEach(n => nodeMap.set(n.id, n));

// Filter large nodes first (top N by degree)
const degree = new Map();
ALL_EDGES.forEach(e => {{
  degree.set(e.source, (degree.get(e.source)||0) + 1);
  degree.set(e.target, (degree.get(e.target)||0) + 1);
}});
ALL_NODES.forEach(n => n.degree = degree.get(n.id) || 0);

// SVG setup
const svg = d3.select('#graph');
const width = window.innerWidth;
const height = window.innerHeight;
svg.attr('viewBox', [0, 0, width, height]);

const g = svg.append('g');

// Zoom
const zoom = d3.zoom().scaleExtent([0.05, 6]).on('zoom', e => g.attr('transform', e.transform));
svg.call(zoom);

// Initial transform
svg.call(zoom.transform, d3.zoomIdentity.translate(width/2, height/2).scale(0.35));

// node radius
function nodeRadius(d) {{
  if (d.group === 'concept') return 4 + Math.min(d.degree * 0.1, 6);
  if (d.group === 'attribute') return 2 + Math.min(d.degree * 0.03, 3);
  return 3 + Math.min(d.degree * 0.08, 8);
}}

// Create elements
const link = g.append('g').selectAll('line')
  .data(ALL_EDGES).join('line')
  .attr('class', 'link')
  .attr('stroke', d => REL_COLORS[d.type] || '#8b949e')
  .attr('stroke-width', d => d.type === 'sub_section_of' ? 1.0 : d.type === 'has_attribute' ? 0.5 : 0.8);

const node = g.append('g').selectAll('g')
  .data(ALL_NODES).join('g')
  .attr('class', 'node')
  .call(d3.drag()
    .on('start', (event, d) => {{ if (!event.active) simulation.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; }})
    .on('drag', (event, d) => {{ d.fx = event.x; d.fy = event.y; }})
    .on('end', (event, d) => {{ if (!event.active) simulation.alphaTarget(0); d.fx = null; d.fy = null; }})
  );

node.append('circle')
  .attr('r', d => nodeRadius(d))
  .attr('fill', d => TYPE_COLORS[d.type] || '#8b949e')
  .attr('stroke', d => d3.color(TYPE_COLORS[d.type] || '#8b949e').darker(0.4))
  .attr('stroke-width', 0.5);

const labels = g.append('g').selectAll('text')
  .data(ALL_NODES.filter(n => n.degree > 3)).join('text')
  .attr('class', 'label')
  .text(d => d.label)
  .attr('dy', d => -nodeRadius(d) - 3);

// Tooltip
const tooltip = d3.select('#tooltip');
node.on('mouseenter', (event, d) => {{
  tooltip.style('display', 'block');
  let html = `<div class="tt-title">${{d.label}}</div>`;
  html += `<div class="tt-row"><span class="tt-label">类型</span><span class="tt-val">${{d.type}}</span></div>`;
  if (d.group) html += `<div class="tt-row"><span class="tt-label">分组</span><span class="tt-val">${{d.group}}</span></div>`;
  html += `<div class="tt-row"><span class="tt-label">连接数</span><span class="tt-val">${{d.degree}}</span></div>`;
  if (d.doc) html += `<div class="tt-row"><span class="tt-label">文档</span><span class="tt-val">${{d.doc}}</span></div>`;
  if (d.chunk) html += `<div class="tt-row"><span class="tt-label">位置</span><span class="tt-val">${{d.chunk}}</span></div>`;
  if (d.definition) html += `<div class="tt-row"><span class="tt-label">定义</span><span class="tt-val">${{d.definition}}</span></div>`;
  tooltip.html(html);
}}).on('mousemove', event => {{
  const x = event.clientX + 15, y = event.clientY - 10;
  tooltip.style('left', (x + 380 > width ? x - 400 : x) + 'px')
         .style('top', Math.max(5, y) + 'px');
}}).on('mouseleave', () => tooltip.style('display', 'none'));

// Simulation
const simulation = d3.forceSimulation(ALL_NODES)
  .force('link', d3.forceLink(ALL_EDGES).id(d => d.id).distance(d => {{
    if (d.type === 'sub_section_of') return 35;
    if (d.type === 'has_attribute') return 55;
    if (d.type === 'related_to') return 70;
    return 50;
  }}))
  .force('charge', d3.forceManyBody().strength(d => -20 - d.degree * 1.5))
  .force('center', d3.forceCenter(0, 0))
  .force('collision', d3.forceCollide().radius(d => nodeRadius(d) + 2));

simulation.on('tick', () => {{
  link.attr('x1', d => d.source.x).attr('y1', d => d.source.y)
      .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
  node.attr('transform', d => `translate(${{d.x}},${{d.y}})`);
  labels.attr('x', d => d.x).attr('y', d => d.y);
}});

// Build legend
const legendNodes = d3.select('#legend-nodes');
ENTITY_TYPES.forEach(t => {{
  legendNodes.append('div').attr('class', 'legend-item')
    .on('click', () => filterByType(t))
    .html(`<span class="legend-dot" style="background:${{TYPE_COLORS[t]}}"></span><span class="legend-label">${{t}}</span>`);
}});

const legendEdges = d3.select('#legend-edges');
RELATION_TYPES.forEach(t => {{
  legendEdges.append('div').attr('class', 'legend-item')
    .on('click', () => filterByRelation(t))
    .html(`<span class="legend-line" style="background:${{REL_COLORS[t]}}"></span><span class="legend-label">${{t}}</span>`);
}});

// Type filter dropdown
const typeSelect = d3.select('#typeFilter');
typeSelect.selectAll('option').data(['all'].concat(ENTITY_TYPES)).join('option')
  .attr('value', d => d).text(d => d === 'all' ? '全部类型' : d);

const relSelect = d3.select('#relationFilter');
relSelect.selectAll('option').data(['all'].concat(RELATION_TYPES)).join('option')
  .attr('value', d => d).text(d => d === 'all' ? '全部关系' : d);

// Filter by type
function filterByType(type) {{
  typeSelect.property('value', type);
  applyFilters();
}}
function filterByRelation(type) {{
  relSelect.property('value', type);
  applyFilters();
}}
typeSelect.on('change', applyFilters);
relSelect.on('change', applyFilters);

function applyFilters() {{
  const selType = typeSelect.property('value');
  const selRel = relSelect.property('value');

  node.classed('dimmed', d => {{
    if (selType === 'all') return false;
    return d.type !== selType;
  }}).classed('highlighted', false);

  link.classed('dimmed', d => {{
    if (selRel === 'all') return false;
    return d.type !== selRel;
  }}).classed('highlighted', false);

  d3.select('#visible-nodes').text(
    selType === 'all' ? ALL_NODES.length : ALL_NODES.filter(n => n.type === selType).length
  );
}}

// Search
const searchInput = d3.select('#search');
searchInput.on('keydown', event => {{
  if (event.key === 'Enter') {{
    const q = searchInput.property('value').trim().toLowerCase();
    if (!q) {{ resetAll(); return; }}
    // Find matching nodes
    const matches = new Set();
    ALL_NODES.forEach(n => {{
      if (n.id.toLowerCase().includes(q) || n.label.toLowerCase().includes(q) ||
          (n.definition && n.definition.toLowerCase().includes(q))) {{
        matches.add(n.id);
        // Also include 1-hop neighbors
        ALL_EDGES.forEach(e => {{
          if (e.source.id === n.id || e.source === n.id) matches.add(e.target.id || e.target);
          if (e.target.id === n.id || e.target === n.id) matches.add(e.source.id || e.source);
        }});
      }}
    }});
    node.classed('highlighted', d => matches.has(d.id))
        .classed('dimmed', d => !matches.has(d.id));
    link.classed('highlighted', d => {{
      const s = d.source.id || d.source;
      const t = d.target.id || d.target;
      return matches.has(s) && matches.has(t);
    }}).classed('dimmed', d => {{
      const s = d.source.id || d.source;
      const t = d.target.id || d.target;
      return !(matches.has(s) && matches.has(t));
    }});
    d3.select('#visible-nodes').text(matches.size);
  }}
}});

function resetAll() {{
  node.classed('highlighted', false).classed('dimmed', false);
  link.classed('highlighted', false).classed('dimmed', false);
  typeSelect.property('value', 'all');
  relSelect.property('value', 'all');
  d3.select('#visible-nodes').text(ALL_NODES.length);
}}

d3.select('#resetBtn').on('click', resetAll);

// Resize
window.addEventListener('resize', () => {{
  const w = window.innerWidth, h = window.innerHeight;
  svg.attr('viewBox', [0, 0, w, h]);
}});

// Progress indicator
let finished = false;
simulation.on('end', () => {{ finished = true; }});

// Auto-stop after 60s to prevent infinite simulation
setTimeout(() => {{ if (!finished) simulation.stop(); }}, 60000);

console.log('KG Visualization ready:', ALL_NODES.length, 'nodes,', ALL_EDGES.length, 'edges');
</script>
</body>
</html>'''

out_path = f"{BASE}/kg_visualization.html"
with open(out_path, 'w', encoding='utf-8') as f:
    f.write(html)

size_mb = os.path.getsize(out_path) / (1024 * 1024)
print(f"\nWritten: {out_path}")
print(f"Size: {size_mb:.1f} MB")
print(f"Nodes: {len(node_list)}, Edges: {len(edges)}")
print("Self-contained, no CDN dependencies. Open directly in browser.")
