import AssessmentComparison from './AssessmentComparison';
import AssessmentControls from './AssessmentControls';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { performanceApi } from '../../api/performanceApi';
import useAuth from '../../hooks/useAuth';
import useTenant from '../../hooks/useTenant';
import Button from '../ui/Button';
import Card from '../ui/Card';
import Form from '../forms/Form';
import QuestionInput from './QuestionInput';

const message = (e) => e?.error?.message || e?.message || 'Unable to load assessments. Please retry.';
const date = (value, zone) => new Intl.DateTimeFormat('en-KE', { dateStyle: 'medium', timeStyle: 'short', timeZone: zone }).format(new Date(value));

function ResponseCard({ detail, stage, onSaved }) {
  const response = detail.responses.find((r) => r.round === detail.round && r.stage === stage);
  const [answers, setAnswers] = useState(response?.answers || {});
  const [outcomes, setOutcomes] = useState(response?.goal_outcomes || {});
  const [confirming, setConfirming] = useState(false);
  const canEdit = stage === 'employee' ? detail.can_self : detail.can_review;
  const questions = detail.questions.filter((q) => q.section === stage);
  const filled = questions.filter((q) => answers[q.id] !== undefined && answers[q.id] !== null && answers[q.id] !== '').length;
  const submit = async (event) => {
    const action = event.nativeEvent.submitter?.value || 'save';
    const result = await performanceApi.respond(detail.id, stage, action, { revision: detail.revision, answers, goal_outcomes: outcomes });
    onSaved(result.data);
    return { success: true };
  };
  return <Card className="min-w-0"><h3 className="text-lg font-bold">{stage === 'employee' ? 'Self Assessment' : 'Manager Assessment'}</h3>
    <p className="mt-2 text-sm">Deadline: {date(stage === 'employee' ? detail.cycle.employee_deadline : detail.cycle.manager_deadline, detail.cycle.timezone)} ({detail.cycle.timezone})</p>
    {response?.submitted_at && <p role="status" className="mt-2 text-sm text-green-800">Submitted {date(response.submitted_at, detail.cycle.timezone)}</p>}
    {!canEdit && !response ? <p className="mt-4 text-slate-600">{stage === 'manager' ? 'Waiting for an authorized manager review. Private drafts and restricted feedback are not displayed.' : 'Self-assessment is not available for viewing yet.'}</p> : <Form onSubmit={submit} values={{ answers, outcomes }} successMessage="Assessment saved." className="mt-5 space-y-5">
      <p aria-live="polite" className="text-sm">{filled} of {questions.length} questions answered</p>
      {questions.map((q) => <QuestionInput key={q.id} question={q} value={canEdit ? answers[q.id] : response?.answers[q.id]} readOnly={!canEdit} onChange={(value) => { setAnswers((old) => ({ ...old, [q.id]: value })); setConfirming(false); }} />)}
      {detail.goals.map((goal) => <fieldset key={goal.id} className="min-w-0 rounded-lg border p-3"><legend className="break-words font-semibold">{goal.title}</legend><p className="text-sm">Original target: {goal.target_value ?? 'Qualitative'} {goal.unit} · {goal.start_date} – {goal.due_date}</p>
        {canEdit ? <>{goal.measurement_type !== 'qualitative' && <label className="mt-2 block text-sm">{stage === 'employee' ? 'Employee-reported actual' : 'Manager-evaluated actual'}<input className="mt-1 w-full rounded border p-2" type="number" step="any" value={outcomes[goal.id]?.actual ?? ''} onChange={(e) => setOutcomes((old) => ({ ...old, [goal.id]: { ...old[goal.id], actual: e.target.value === '' ? null : Number(e.target.value) } }))} /></label>}<label className="mt-2 block text-sm">Commentary<textarea className="mt-1 w-full rounded border p-2" value={outcomes[goal.id]?.commentary || ''} onChange={(e) => setOutcomes((old) => ({ ...old, [goal.id]: { ...old[goal.id], commentary: e.target.value } }))} /></label></> : <p className="mt-2 whitespace-pre-wrap break-words">Actual: {response?.goal_outcomes?.[goal.id]?.actual ?? 'Not scored'}<br />{response?.goal_outcomes?.[goal.id]?.commentary}</p>}
      </fieldset>)}
      {canEdit && <div className="flex flex-wrap gap-3"><Button type="submit" value="save" variant="secondary">Save &amp; Finish Later</Button>{confirming ? <><p className="w-full text-sm">Submission locks these answers. Confirm they are complete and accurate.</p><Button type="submit" value="submit">Confirm Submission</Button><Button type="button" variant="ghost" onClick={() => setConfirming(false)}>Keep editing</Button></> : <Button type="button" onClick={() => setConfirming(true)}>Submit Assessment</Button>}</div>}
    </Form>}
  </Card>;
}

function Panel({ employeeId, taskOnly = false }) {
  const [params] = useSearchParams();
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState(params.get('assignment') || '');
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    performanceApi.assignments({ employee_id: employeeId, page, tasks: taskOnly ? 'true' : undefined }).then(({ data }) => {
      if (!active) return;
      setItems(data.items); setPages(data.meta.pages);
      setSelected((old) => old || data.items[0]?.id || '');
    }).catch((e) => { if (active) setError(message(e)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [employeeId, page, refresh, taskOnly]);
  useEffect(() => {
    let active = true;
    if (selected && !taskOnly) performanceApi.detail(selected).then(({ data }) => { if (active) setDetail(data); }).catch((e) => { if (active) setError(message(e)); });
    return () => { active = false; };
  }, [selected, refresh, taskOnly]);
  return <section className="min-w-0 space-y-4" aria-label="Performance assessments">
    <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="text-xl font-bold">{taskOnly ? 'Assessment tasks' : 'Assessments'}</h2><Button variant="secondary" onClick={() => setRefresh((n) => n + 1)}>Refresh assessments</Button></div>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    {loading ? <p role="status">Loading assessments…</p> : !items.length ? <p>No assessments available in your authorized scope.</p> : taskOnly ? <ul className="space-y-3">{items.map((item) => <li key={item.id}><Link className="font-semibold text-blue-700 underline" to={`/performance?assignment=${item.id}`}>{item.name} — {item.employee.name}</Link><p className="text-sm">{item.state.replaceAll('_', ' ')}</p></li>)}</ul> : <label className="block text-sm font-semibold">Review period<select className="mt-2 w-full rounded-lg border p-2" value={selected} onChange={(e) => setSelected(e.target.value)}>{items.map((item) => <option key={item.id} value={item.id}>{item.name} — {item.employee.name} — {item.state.replaceAll('_', ' ')}</option>)}</select></label>}
    {pages > 1 && <div className="flex gap-3"><Button disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><span>Page {page} of {pages}</span><Button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</Button></div>}
    {detail && detail.id === selected && !taskOnly && <><p role="status">{detail.state === 'completed' ? 'Ready for HR Review · completed' : detail.state.replaceAll('_', ' ')} · Cycle {detail.cycle.state}{detail.overdue ? ' · Overdue' : ''} · Round {detail.round}</p><p className="text-sm">{detail.cycle.period_start} – {detail.cycle.period_end}. Opens {date(detail.cycle.opens_at, detail.cycle.timezone)}. Late policy: {detail.cycle.late_policy === 'allow' ? 'Late submissions allowed while cycle is open' : 'Deadline enforced'}.</p><p className="text-sm text-slate-600">Automated deadline reminders are unavailable. Saved drafts are private; feedback release: {detail.cycle.feedback_policy === 'completed' ? 'after completion' : 'HR only'}.</p>{detail.state === 'completed' && ['employee', 'manager'].every((stage) => detail.responses.some((r) => r.round === detail.round && r.stage === stage && r.state === 'submitted')) ? <AssessmentComparison detail={detail} /> : <div className="grid min-w-0 grid-cols-1 gap-5 lg:grid-cols-2">{['employee', 'manager'].map((stage) => <ResponseCard key={`${detail.id}:${detail.round}:${stage}`} detail={detail} stage={stage} onSaved={setDetail} />)}</div>}<AssessmentControls key={`${detail.id}:${detail.revision}:${detail.cycle.revision}`} detail={detail} onSaved={setDetail} /><details><summary>Previous submitted rounds</summary>{detail.responses.filter((r) => r.round < detail.round && r.state === 'submitted').map((r) => <section key={r.id} className="mt-4 space-y-3"><h3 className="font-semibold">Round {r.round} · {r.stage}</h3>{detail.questions.filter((q) => q.section === r.stage).map((q) => <QuestionInput key={q.id} question={q} value={r.answers[q.id]} readOnly />)}</section>)}</details><details><summary>Assessment history</summary><ul>{detail.history.map((event, index) => <li key={index} className="mt-2 text-sm">{event.action.replace('performance.', '').replaceAll('_', ' ')} — {date(event.created_at, detail.cycle.timezone)}</li>)}</ul></details></>}
  </section>;
}

export default function AssessmentPanel(props) {
  const { user } = useAuth();
  const { tenantId } = useTenant();
  const allowed = ['self', 'review', 'admin', 'read_all'].some((p) => user?.permissions?.includes(`performance:${p}`));
  if (!allowed) return <p>Your account does not have assessment access.</p>;
  return <Panel key={`${user.id}:${tenantId || user.tenant_id}:${props.employeeId || ''}`} {...props} />;
}
