import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { performanceApi } from '../../api/performanceApi';
import Button from '../ui/Button';
import Card from '../ui/Card';
export default function ReviewDashboard({ cycles, employees = [], departments = [] }) {
  const [filters, setFilters] = useState({ cycle_id: '', state: '', manager_id: '', department_id: '', location: '', overdue: '' });
  const [page, setPage] = useState(1);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    performanceApi.assignments({ ...filters, page }).then(({ data }) => { if (active) { setResult(data); setError(''); } }).catch((e) => { if (active) setError(e?.error?.message || 'Unable to load reviews'); });
    return () => { active = false; };
  }, [filters, page]);
  const update = (name, value) => { setFilters({ ...filters, [name]: value }); setPage(1); };
  const cls = 'mt-1 w-full rounded border p-2';
  return <Card><h2 className="text-xl font-bold">Completed and outstanding reviews</h2><div className="my-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4"><label>Review cycle<select className={cls} value={filters.cycle_id} onChange={(e) => update('cycle_id', e.target.value)}><option value="">All cycles</option>{cycles.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Review status<select className={cls} value={filters.state} onChange={(e) => update('state', e.target.value)}><option value="">All statuses</option>{['not_started', 'employee_in_progress', 'awaiting_manager', 'manager_in_progress', 'completed', 'cancelled'].map((s) => <option key={s} value={s}>{s === 'completed' ? 'Ready for HR Review' : s.replaceAll('_', ' ')}</option>)}</select></label><label>Reviewer<select className={cls} value={filters.manager_id} onChange={(e) => update('manager_id', e.target.value)}><option value="">All reviewers</option>{employees.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}</select></label><label>Department<select className={cls} value={filters.department_id} onChange={(e) => update('department_id', e.target.value)}><option value="">All departments</option>{departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></label><label>Work location<input className={cls} value={filters.location} onChange={(e) => update('location', e.target.value)} /></label><label className="flex gap-2"><input type="checkbox" checked={filters.overdue === 'true'} onChange={(e) => update('overdue', e.target.checked ? 'true' : '')} />Overdue only</label></div>{error && <p role="alert">{error}</p>}<ul className="space-y-3">{result?.items.map((a) => <li key={a.id}><Link className="font-semibold text-blue-700 underline" to={`/performance?assignment=${a.id}`}>{a.employee.name} — {a.name}</Link><p>{a.state === 'completed' ? 'Ready for HR Review' : a.state.replaceAll('_', ' ')}</p></li>)}</ul>{result?.meta.total === 0 && <p>No reviews match these filters.</p>}<div className="mt-4 flex items-center gap-3"><Button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous reviews</Button><span>Page {page} of {result?.meta.pages || 1}</span><Button disabled={!result || page >= result.meta.pages} onClick={() => setPage(page + 1)}>Next reviews</Button></div></Card>;
}
