import { DbTableItem } from '../api/client';
import { GraphEdge, GraphNode } from '../data/sample';
import { Icon } from './Icon';
import { glass } from '../styles/tokens';

export function SequenceDiagram({ nodes, edges }: { nodes: GraphNode[]; edges: GraphEdge[] }) {
  const actors = nodes.length >= 3 ? nodes.slice(0, 5).map(n => n.name.slice(0, 18)) : ['Frontend', 'API Gateway', 'Auth', 'Redis', 'PostgreSQL'];
  const steps: [number, number, string][] = edges.length >= 2
    ? edges.slice(0, 9).map(e => [
        Math.min(actors.length - 1, e.fromIndex % actors.length),
        Math.min(actors.length - 1, e.toIndex % actors.length === e.fromIndex % actors.length ? (e.toIndex + 1) % actors.length : e.toIndex % actors.length),
        e.label,
      ])
    : [[0, 1, 'POST /login · credentials'], [1, 2, 'Validate credentials'], [2, 3, 'GET session key'], [3, 2, 'Cache miss'], [2, 4, 'SELECT user by email'], [4, 2, 'User record + password hash'], [2, 3, 'SET session · TTL 24h'], [2, 1, 'Signed session token'], [1, 0, '200 OK · session cookie']];
  return <div className="h-full overflow-auto px-5 pb-20 pt-20">
    <svg viewBox="0 0 850 650" className="mx-auto w-full min-w-[600px] max-w-4xl" role="img" aria-label="Request and dependency sequence across components">
      <defs><marker id="sequence-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#c4b5fd"/></marker></defs>
      {actors.map((actor, i) => <g key={`${actor}-${i}`}>
        <rect x={i * 166 + 8} y="0" width="142" height="48" rx="12" className="fill-white/[0.06] stroke-white/[0.14] light:fill-slate-900/5 light:stroke-slate-900/10"/>
        <text x={i * 166 + 79} y="29" textAnchor="middle" fill="var(--atlas-text)" fontSize="14">{actor}</text>
        <path d={`M${i * 166 + 79} 48V625`} className="stroke-indigo-300/40 light:stroke-slate-900/30" strokeDasharray="5 7"/>
      </g>)}
      {steps.map(([a, b, text], i) => { const y = 93 + i * 59; return <g key={`${text}-${i}`}><path d={`M${a * 166 + 79} ${y}H${b * 166 + 79}`} stroke={a < b ? '#67e8f9' : '#c4b5fd'} strokeWidth="1.5" strokeDasharray={a > b ? '5 4' : undefined} markerEnd="url(#sequence-arrow)"/><text x={(a + b) * 83 + 79} y={y - 10} textAnchor="middle" fill="var(--atlas-body)" fontSize="12">{i + 1}. {text}</text><rect x={b * 166 + 75} y={y} width="8" height="24" rx="2" fill="#a5b4fc"/></g>; })}
    </svg>
  </div>;
}

export function DatabaseDiagram({ dbTables }: { dbTables: DbTableItem[] }) {
  const defaultTables = [
    { name: 'users', x: 20, y: 30, fields: ['id · uuid · PK', 'email · varchar(255)', 'password_hash · text', 'created_at · timestamp'] },
    { name: 'orders', x: 370, y: 30, fields: ['id · uuid · PK', 'user_id · uuid · FK', 'total · decimal', 'status · order_status'] },
    { name: 'products', x: 20, y: 330, fields: ['id · uuid · PK', 'name · varchar(255)', 'price · decimal', 'stock · integer'] },
    { name: 'order_items', x: 370, y: 330, fields: ['id · uuid · PK', 'order_id · uuid · FK', 'product_id · uuid · FK', 'quantity · integer'] },
  ];
  const tables = dbTables.length
    ? dbTables.slice(0, 4).map((t, i) => ({
        name: t.name,
        x: i % 2 === 0 ? 20 : 370,
        y: i < 2 ? 30 : 330,
        fields: t.fields.length ? t.fields : ['id · uuid · PK'],
      }))
    : defaultTables;
  return <div className="h-full overflow-auto px-5 pb-20 pt-20"><div className="relative mx-auto h-[600px] w-[650px]">
    <svg className="absolute inset-0 h-full w-full" role="img" aria-label="Database schema relationships">{tables.length > 1 && ['M280 115H370', ...(tables.length > 2 ? ['M500 250V330'] : []), ...(tables.length > 3 ? ['M280 415H370'] : [])].map((d, i) => <g key={d}><path d={d} fill="none" stroke="#a5b4fc" strokeWidth="2"/><text x={i === 1 ? 510 : 294} y={i === 0 ? 104 : i === 1 ? 295 : 404} fill="var(--atlas-body)" fontSize="12">1 : N</text></g>)}</svg>
    {tables.map(t => <div key={t.name} className={`${glass} absolute w-[260px] rounded-2xl`} style={{ left: t.x, top: t.y }}><h3 className="flex items-center gap-2 border-b border-white/15 light:border-slate-900/10 p-4 font-mono text-sm font-medium text-cyan-200 light:text-cyan-800"><Icon name="database"/>{t.name}</h3><div className="p-3">{t.fields.map(field => <p key={field} className="px-1 py-2 font-mono text-sm text-[var(--atlas-body)]">{field}</p>)}</div></div>)}
  </div></div>;
}
