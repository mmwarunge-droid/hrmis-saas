import { departmentApi } from '../api/departmentApi';
import ReviewDashboard from '../components/performance/ReviewDashboard';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { performanceApi } from '../api/performanceApi';
import { employeeApi } from '../api/employeeApi';
import { goalApi } from '../api/goalApi';
import useAuth from '../hooks/useAuth';
import useTenant from '../hooks/useTenant';
import AssessmentPanel from '../components/performance/AssessmentPanel';
import QuestionInput from '../components/performance/QuestionInput';
import Form from '../components/forms/Form';
import Button from '../components/ui/Button';
import Card from '../components/ui/Card';

const types = ['short_text', 'long_text', 'single_choice', 'multiple_choice', 'rating', 'yes_no', 'numeric'];
const field = 'mt-1 block w-full min-w-0 rounded-lg border border-slate-300 bg-white p-2';
const newQuestion = (section = 'employee') => ({ id: crypto.randomUUID(), section, type: 'long_text', label: '', required: true, description: '', options: ['Met expectations', 'Needs improvement'], min: 1, max: 5 });
const errorText = (e) => e?.error?.message || 'Unable to complete the request.';

function Administration() {
  const { user } = useAuth();
  const admin = user.permissions.includes('performance:admin');
  const [loading, setLoading] = useState(true);
  const [templates, setTemplates] = useState([]);
  const [cycles, setCycles] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [employeePage, setEmployeePage] = useState(1);
  const [employeePages, setEmployeePages] = useState(1);
  const [description, setDescription] = useState('');
  const [goals, setGoals] = useState([]);
  const [title, setTitle] = useState('');
  const [questions, setQuestions] = useState([newQuestion(), newQuestion('manager')]);
  const [version, setVersion] = useState(null);
  const [preview, setPreview] = useState(false);
  const [cycle, setCycle] = useState(null);
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [cycleForm, setCycleForm] = useState({ name: '', version_id: '', employee_ids: [], department_id: '', location: '', goal_ids: [], period_start: '', period_end: '', opens_at: '', employee_deadline: '', manager_deadline: '', timezone: 'UTC', reminder_offsets: [7, 3, 1, 0], reminders_enabled: false, late_policy: 'allow', feedback_policy: 'completed' });
  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const result = await performanceApi.cycles();
        if (!active) return;
        setCycles(result.data.items);
        if (user.permissions.includes('performance:read_all')) { const stats = await performanceApi.summary(); if (active) setSummary(stats.data); }
        const references = await Promise.allSettled([employeeApi.options(), departmentApi.list()]);
        if (active) { if (references[0].status === 'fulfilled') setEmployees(references[0].value.data.items); if (references[1].status === 'fulfilled') setDepartments(references[1].value.data.items || references[1].value.data); }
        if (admin) {
          const results = await Promise.all([performanceApi.templates(), employeeApi.list({ per_page: 100 }), goalApi.list({ per_page: 100 })]);
          if (active) { setTemplates(results[0].data.items); setEmployees(results[1].data.items); setEmployeePage(1); setEmployeePages(results[1].data.meta?.pages || 1); setGoals(results[2].data.items); }
        }
      } catch (e) { if (active) setError(errorText(e)); } finally { if (active) setLoading(false); }
    };
    load(); return () => { active = false; };
  }, [admin, refresh, user.permissions]);
  const act = async (operation) => { setError(''); try { await operation(); setRefresh((n) => n + 1); } catch (e) { setError(errorText(e)); } };
  const updateQ = (index, patch) => { setQuestions((old) => old.map((q, i) => i === index ? { ...q, ...patch } : q)); setPreview(false); };
  const reorder = (index, offset) => { setQuestions((old) => { const next = [...old]; [next[index], next[index + offset]] = [next[index + offset], next[index]]; return next; }); setPreview(false); };
  const saveTemplate = async () => {
    const result = version?.state === 'draft' ? await performanceApi.templateAction(version.id, 'save', { revision: version.revision, questions }) : await performanceApi.createTemplate({ title, description, questions });
    setVersion(result.data); setPreview(false); setRefresh((n) => n + 1); return { success: true };
  };
  const publishedTemplates = templates.filter((t) => t.state === 'published' && !t.archived);
  const populationMode = cycleForm.employee_ids.length ? 'manual' : cycleForm.department_id || cycleForm.location ? 'filtered' : 'none';
  const scrollToTemplate = () => document.getElementById('assessment-template-builder')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  if (loading) return <p role="status">Loading performance administration…</p>;
  return <div className="space-y-6">
    <p className="text-sm text-slate-600">Assessment notifications are in-app only; assessment emails are not enabled. Submitted assessment history is preserved.</p>
    <p className="text-sm text-slate-600">This administration view shows the first 20 template versions and review cycles, and the first 100 goals. Catalogue search and further catalogue pages are not yet available.</p>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    {summary && <Card><h2 className="text-xl font-bold">Review progress</h2><p>{summary.total} assigned · {summary.completion_percent}% complete</p><ul className="mt-3 flex flex-wrap gap-4">{Object.entries(summary.counts).map(([state, count]) => <li key={state}>{state.replaceAll('_', ' ')}: {count}</li>)}</ul></Card>}
    {admin && <div id="assessment-template-builder" className="scroll-mt-24"><Card><h2 className="text-xl font-bold">Assessment template builder</h2><p className="mt-2 text-sm text-slate-600">Build a questionnaire with separate employee and manager questions, save a draft, preview it, then publish it. Only published templates are available for review cycles.</p>{version && <Button type="button" variant="secondary" onClick={() => { setVersion(null); setTitle(''); setDescription(''); setQuestions([newQuestion(), newQuestion('manager')]); setPreview(false); }}>Create a new template</Button>}<Form onSubmit={saveTemplate} values={{ title, description, questions }} className="mt-4 space-y-4"><label className="block">Title<input className={field} required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} disabled={Boolean(version)} /></label><label className="block">Assessment description<textarea className={field} maxLength={10000} value={description} onChange={(e) => setDescription(e.target.value)} disabled={Boolean(version)} /></label>
      {questions.map((q, index) => <fieldset key={q.id} className="min-w-0 space-y-3 rounded-lg border p-4"><legend>Question {index + 1}</legend><div className="grid min-w-0 gap-3 md:grid-cols-2"><label>Section<select className={field} value={q.section} onChange={(e) => updateQ(index, { section: e.target.value })}><option value="employee">Self Assessment</option><option value="manager">Manager Assessment</option></select></label><label>Type<select className={field} value={q.type} onChange={(e) => updateQ(index, { type: e.target.value })}>{types.map((type) => <option key={type} value={type}>{type.replaceAll('_', ' ')}</option>)}</select></label></div><label className="block">Question<input className={field} required value={q.label} onChange={(e) => updateQ(index, { label: e.target.value })} /></label><label className="block">Instructions<textarea className={field} value={q.description} onChange={(e) => updateQ(index, { description: e.target.value })} /></label><label className="flex gap-2"><input type="checkbox" checked={q.required} onChange={(e) => updateQ(index, { required: e.target.checked })} />Required</label>
        {q.type.includes('choice') && <label className="block">Choices (one per line)<textarea className={field} value={q.options.join('\n')} onChange={(e) => updateQ(index, { options: e.target.value.split('\n') })} /></label>}
        {['rating', 'numeric'].includes(q.type) && <div className="grid gap-3 sm:grid-cols-2">{['min', 'max'].map((bound) => <label key={bound}>{bound === 'min' ? 'Minimum' : 'Maximum'}<input type="number" className={field} value={q[bound]} onChange={(e) => updateQ(index, { [bound]: Number(e.target.value) })} /></label>)}<label>Scale meaning<input className={field} value={q.scale_description || ''} onChange={(e) => updateQ(index, { scale_description: e.target.value })} /></label></div>}
        <div className="flex flex-wrap gap-2"><Button type="button" variant="secondary" disabled={index === 0} onClick={() => reorder(index, -1)}>Move up</Button><Button type="button" variant="secondary" disabled={index === questions.length - 1} onClick={() => reorder(index, 1)}>Move down</Button><Button type="button" variant="danger" onClick={() => { setQuestions(questions.filter((_, i) => i !== index)); setPreview(false); }}>Remove question</Button></div></fieldset>)}
      <div className="flex flex-wrap gap-3"><Button type="button" variant="secondary" onClick={() => { setQuestions([...questions, newQuestion()]); setPreview(false); }}>Add question</Button><Button type="submit">Save template draft</Button></div>
    </Form>
      {version?.state === 'draft' && <div className="mt-4 flex flex-wrap gap-3"><Button variant="secondary" onClick={() => act(async () => { await saveTemplate(); })}>Save latest changes</Button><Button onClick={() => act(async () => { const saved = await performanceApi.templateAction(version.id, 'save', { revision: version.revision, questions }); const result = await performanceApi.templateAction(version.id, 'preview', { revision: saved.data.revision }); setVersion(result.data); setPreview(true); })}>Preview saved template</Button>{preview && <Button onClick={() => act(async () => { const result = await performanceApi.templateAction(version.id, 'publish', { revision: version.revision }); setVersion(result.data); setPreview(false); })}>Publish template</Button>}</div>}
      {preview && <section aria-label="Assessment preview" className="mt-5 space-y-4 rounded border bg-slate-50 p-4">{version.questions.map((q) => <div key={q.id}><p className="text-xs uppercase">{q.section}</p><QuestionInput question={q} value={null} onChange={() => {}} /></div>)}</section>}
      <ul className="mt-5 space-y-3">{templates.map((t) => <li key={t.id} className="flex flex-wrap items-center gap-3"><span>{t.title} v{t.number} · {t.state}{t.archived ? ' · archived' : ''}</span><Button variant="secondary" onClick={() => { setVersion(t); setTitle(t.title); setQuestions(t.questions); setPreview(false); }}>Open</Button><Button variant="secondary" onClick={() => act(async () => { const result = await performanceApi.templateAction(t.id, 'duplicate', {}); setVersion(result.data); setTitle(result.data.title); setQuestions(result.data.questions); setPreview(false); })}>Duplicate version</Button><Button variant="ghost" onClick={() => act(() => performanceApi.templateAction(t.id, 'archive', {}))}>Archive</Button></li>)}</ul>
    </Card></div>}
    {admin && <Card><h2 className="text-xl font-bold">Create review cycle</h2><p className="mt-2 text-sm text-slate-600">Select an existing published assessment questionnaire, or create and publish one above before saving a review cycle.</p><Form className="mt-4 space-y-4" values={cycleForm} onSubmit={async () => { const payload = { ...cycleForm }; for (const key of ['opens_at', 'employee_deadline', 'manager_deadline']) payload[key] = `${cycleForm[key]}:00Z`; const result = await performanceApi.createCycle(payload); setCycle(result.data); setRefresh((n) => n + 1); return { success: true }; }}>
      <label className="block">Cycle name<input required className={field} value={cycleForm.name} onChange={(e) => setCycleForm({ ...cycleForm, name: e.target.value })} /></label><label className="block">Published template<select required className={field} value={cycleForm.version_id} onChange={(e) => setCycleForm({ ...cycleForm, version_id: e.target.value })}><option value="">Select template</option>{publishedTemplates.map((t) => <option key={t.id} value={t.id}>{t.title} v{t.number}</option>)}</select></label>
      {publishedTemplates.length === 0 ? <div role="status" className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"><p className="font-semibold">No published assessment template was found in the loaded list.</p><p className="mt-1">Create a questionnaire in the Assessment template builder, save it, preview it and publish it before creating this cycle.</p><Button type="button" variant="secondary" onClick={scrollToTemplate}>Go to template builder</Button></div> : <p className="text-sm text-slate-600">Need a different questionnaire? <button type="button" className="font-semibold text-blue-700 underline" onClick={scrollToTemplate}>Open the template builder</button>.</p>}
      <div className="grid min-w-0 gap-4 md:grid-cols-2">{['period_start', 'period_end', 'opens_at', 'employee_deadline', 'manager_deadline'].map((key) => <label key={key}>{key.replaceAll('_', ' ')}{key.includes('deadline') || key === 'opens_at' ? ' (UTC)' : ''}<input required type={key.startsWith('period') ? 'date' : 'datetime-local'} className={field} value={cycleForm[key]} onChange={(e) => setCycleForm({ ...cycleForm, [key]: e.target.value })} /></label>)}<label>Display timezone<input className={field} value={cycleForm.timezone} onChange={(e) => setCycleForm({ ...cycleForm, timezone: e.target.value })} /></label></div>
      <label className="block">Select individual employees (optional when using department or location)<select multiple required={!cycleForm.department_id && !cycleForm.location} className={field} value={cycleForm.employee_ids} onChange={(e) => setCycleForm({ ...cycleForm, employee_ids: [...e.target.selectedOptions].map((o) => o.value), department_id: '', location: '' })}>{employees.map((e) => <option key={e.id} value={e.id}>{e.full_name || `${e.first_name} ${e.last_name}`}</option>)}</select></label><p className="text-sm text-slate-600">{employees.length} employees loaded in the selection list{employeePages > 1 ? ` (page ${employeePage} of ${employeePages}; load more to select people individually)` : ''}. This is not necessarily the total number of employees in your organization. Publication is limited to 500 eligible employees per cycle, each with an active authorized line manager.</p>
      {employeePage < employeePages && <Button type="button" variant="secondary" onClick={async () => { try { const result = await employeeApi.list({ page: employeePage + 1, per_page: 100 }); setEmployees((old) => [...old, ...result.data.items]); setEmployeePage(employeePage + 1); } catch (e) { setError(errorText(e)); } }}>Load more employees</Button>}
      <div className="grid gap-3 md:grid-cols-2"><label>Department population<select className={field} value={cycleForm.department_id} onChange={(e) => setCycleForm({ ...cycleForm, department_id: e.target.value, employee_ids: [] })}><option value="">No department filter</option>{departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></label><label>Work location population<input className={field} value={cycleForm.location} onChange={(e) => setCycleForm({ ...cycleForm, location: e.target.value, employee_ids: [] })} /></label></div>
      <div role="status" className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-slate-800">{populationMode === 'filtered' ? 'Population mode: eligible employees matching the selected department and/or work location will be identified automatically by the server. You do not need to select people individually. The exact recipients and their line managers are validated when you preview and publish the cycle.' : populationMode === 'manual' ? `${cycleForm.employee_ids.length} employee(s) selected individually. Department and location filters have been cleared to avoid accidental exclusion.` : 'Choose individual employees OR a department/work location. A department-based cycle automatically includes eligible members of that department, subject to the 500-person cap and manager checks.'}</div>
      <label className="block">Goals to review<select multiple className={field} value={cycleForm.goal_ids} onChange={(e) => setCycleForm({ ...cycleForm, goal_ids: [...e.target.selectedOptions].map((o) => o.value) })}>{goals.map((g) => <option key={g.id} value={g.id}>{g.title}</option>)}</select></label>
      <label className="block">Reminder days before deadline (negative values mean after)<input className={field} value={cycleForm.reminder_offsets.join(',')} onChange={(e) => setCycleForm({ ...cycleForm, reminder_offsets: e.target.value ? e.target.value.split(',').map(Number) : [] })} /></label><label className="flex gap-2"><input type="checkbox" checked={cycleForm.reminders_enabled} onChange={(e) => setCycleForm({ ...cycleForm, reminders_enabled: e.target.checked })} />Store reminder preference</label><p className="text-sm">Automated reminders are unavailable until scheduler integration is approved.</p>
      <label className="block">Late submissions<select className={field} value={cycleForm.late_policy} onChange={(e) => setCycleForm({ ...cycleForm, late_policy: e.target.value })}><option value="allow">Allow while cycle is open</option><option value="block">Block after deadline</option></select></label><label className="block">Employee access to manager feedback<select className={field} value={cycleForm.feedback_policy} onChange={(e) => setCycleForm({ ...cycleForm, feedback_policy: e.target.value })}><option value="completed">After completion</option><option value="hr_only">HR only</option></select></label><Button type="submit">Save cycle draft</Button>
    </Form>{cycle && <div className="mt-5"><p>{cycle.name} · {cycle.population.length} employees · {cycle.state}</p>{cycle.state === 'draft' && <Button onClick={() => act(async () => { await performanceApi.cycleAction(cycle.id, 'preview', { revision: cycle.revision }); setCycle({ ...cycle, previewed: true }); })}>Preview cycle</Button>}{cycle.previewed && cycle.state === 'draft' && <div className="mt-4"><p>{cycle.period_start} – {cycle.period_end}. Self deadline {cycle.employee_deadline}; manager deadline {cycle.manager_deadline}. {cycle.population.length} employees.</p><Button onClick={() => act(async () => { const result = await performanceApi.cycleAction(cycle.id, 'publish', { revision: cycle.revision }); setCycle(result.data); })}>Publish cycle</Button></div>}</div>}</Card>}
    <ReviewDashboard cycles={cycles} employees={employees} departments={departments} />
    <Card><h2 className="text-xl font-bold">Review cycles</h2><ul className="mt-4 space-y-3">{cycles.map((c) => <li key={c.id}>{c.name} · {c.state} · {c.period_start} – {c.period_end}{admin && c.state === 'draft' && <Button variant="ghost" onClick={() => setCycle(c)}>Review draft</Button>}</li>)}</ul></Card>
  </div>;
}

export default function Performance() {
  const { user } = useAuth();
  const { tenantId } = useTenant();
  const [tab, setTab] = useState('assessments');
  const admin = ['performance:admin', 'performance:read_all'].some((p) => user?.permissions?.includes(p));
  return <div className="min-w-0 space-y-6"><h1 className="text-2xl font-bold">Performance</h1><nav className="flex flex-wrap gap-3" aria-label="Performance views"><Link className="rounded border p-2 text-blue-700" to="/goals">Goals</Link><Button variant={tab === 'assessments' ? 'primary' : 'secondary'} onClick={() => setTab('assessments')}>Assessments</Button>{admin && <Button variant={tab === 'admin' ? 'primary' : 'secondary'} onClick={() => setTab('admin')}>Administration</Button>}</nav>{tab === 'admin' && admin ? <Administration key={`${user.id}:${tenantId || user.tenant_id}`} /> : <AssessmentPanel />}</div>;
}
