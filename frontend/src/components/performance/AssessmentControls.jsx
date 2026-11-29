import { employeeApi } from '../../api/employeeApi';
import { useState } from 'react';
import useAuth from '../../hooks/useAuth';
import { performanceApi } from '../../api/performanceApi';
import Form from '../forms/Form';
import Button from '../ui/Button';
export default function AssessmentControls({ detail, onSaved }) {
  const { user } = useAuth();
  const [reason, setReason] = useState('');
  const [reviewer, setReviewer] = useState('');
  const [candidates, setCandidates] = useState([]);
  const [lookupError, setLookupError] = useState('');
  const [delegate, setDelegate] = useState(false);
  const [employeeDue, setEmployeeDue] = useState(detail.cycle.employee_deadline.slice(0, 16));
  const [managerDue, setManagerDue] = useState(detail.cycle.manager_deadline.slice(0, 16));
  const permissions = user?.permissions || [];
  const admin = permissions.includes('performance:admin');
  if (!admin && !permissions.includes('performance:reassign') && !permissions.includes('performance:reopen')) return null;
  return <details className="rounded border p-4" onToggle={async (event) => { if (event.currentTarget.open && permissions.includes('performance:reassign') && !candidates.length) { try { const result = await employeeApi.options(); setCandidates(result.data.items.filter((e) => e.id !== detail.employee_id && ['active', 'probation'].includes(e.employment_status))); } catch { setLookupError('Unable to load reviewer choices. Close and reopen to retry.'); } } }}><summary className="font-semibold">Audited administrative actions</summary><p className="my-3 text-sm">These actions change workflow state. They never rewrite submitted answers. Reopening starts a new employee and manager review round.</p><Form values={{ reason, reviewer, delegate, employeeDue, managerDue }} onSubmit={async (event) => {
    const action = event.nativeEvent.submitter.value;
    if (action === 'extend') {
      await performanceApi.cycleAction(detail.cycle.id, 'extend', { revision: detail.cycle.revision, reason, employee_deadline: `${employeeDue}:00Z`, manager_deadline: `${managerDue}:00Z` });
      onSaved((await performanceApi.detail(detail.id)).data);
    } else onSaved((await performanceApi.assignmentAction(detail.id, action, { revision: detail.revision, reason, reviewer_employee_id: reviewer, delegate })).data);
    return { success: true };
  }} className="space-y-4"><label className="block">Reason for change<textarea required maxLength={1000} className="mt-1 w-full rounded border p-2" value={reason} onChange={(e) => setReason(e.target.value)} /></label>
    {permissions.includes('performance:reassign') && !['completed', 'cancelled'].includes(detail.state) && <fieldset className="space-y-3"><legend>Reviewer reassignment</legend>{lookupError && <p role="alert">{lookupError}</p>}<p className="text-sm">The selected person must have an active account with assessment-review permission.</p><label className="block">New reviewer<select className="mt-1 w-full rounded border p-2" value={reviewer} onChange={(e) => setReviewer(e.target.value)}><option value="">Select an authorized reviewer</option>{candidates.map((e) => <option key={e.id} value={e.id}>{e.full_name} — {e.job_title}</option>)}</select></label><label className="flex gap-2"><input type="checkbox" checked={delegate} onChange={(e) => setDelegate(e.target.checked)} />Explicitly delegate to a reviewer outside the current reporting line</label><Button type="submit" value="reassign" disabled={!reviewer}>Confirm reassignment</Button></fieldset>}
    {permissions.includes('performance:reopen') && detail.state === 'completed' && <Button type="submit" value="reopen">Confirm reopen as new round</Button>}
    {admin && <fieldset className="space-y-3"><legend>Extend deadlines for the entire cycle</legend><label className="block">Employee deadline (UTC)<input type="datetime-local" className="mt-1 w-full rounded border p-2" value={employeeDue} onChange={(e) => setEmployeeDue(e.target.value)} /></label><label className="block">Manager deadline (UTC)<input type="datetime-local" className="mt-1 w-full rounded border p-2" value={managerDue} onChange={(e) => setManagerDue(e.target.value)} /></label><Button type="submit" value="extend">Confirm cycle deadline extension</Button></fieldset>}
  </Form></details>;
}
