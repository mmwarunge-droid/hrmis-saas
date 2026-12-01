import QuestionInput from './QuestionInput';

const formatDate = (value, zone) => value ? new Intl.DateTimeFormat('en-KE', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: zone,
}).format(new Date(value)) : 'Not submitted';

// Pair questions only when their labels and input types match. Keep unmatched
// questions visible in their original column instead of comparing unrelated data.
export function comparisonRows(questions) {
  const managers = questions.filter((q) => q.section === 'manager');
  const used = new Set();
  const rows = questions.filter((q) => q.section === 'employee').map((employee) => {
    const manager = managers.find((q) => !used.has(q.id) && q.type === employee.type
      && q.label.trim().toLocaleLowerCase() === employee.label.trim().toLocaleLowerCase());
    if (manager) used.add(manager.id);
    return { employee, manager };
  });
  return [...rows, ...managers.filter((q) => !used.has(q.id)).map((manager) => ({ manager }))];
}

function QuestionCell({ question, response }) {
  return <div className="min-w-0 p-4 md:p-5 [overflow-wrap:anywhere]">
    {question ? <QuestionInput question={question} value={response.answers[question.id]} readOnly />
      : <p className="text-sm text-slate-500">No corresponding question in this section.</p>}
  </div>;
}

function GoalCell({ goal, response }) {
  const outcome = response.goal_outcomes?.[goal.id];
  return <div className="min-w-0 p-4 md:p-5 [overflow-wrap:anywhere]">
    <h5 className="font-semibold">{goal.title}</h5>
    <p className="mt-2 text-sm">Original target: {goal.target_value ?? 'Qualitative'} {goal.unit} · {goal.start_date} – {goal.due_date}</p>
    <p className="mt-2 whitespace-pre-wrap">Actual: {outcome?.actual ?? 'Not scored'}</p>
    <p className="whitespace-pre-wrap">{outcome?.commentary || 'No commentary supplied.'}</p>
  </div>;
}

export default function AssessmentComparison({ detail }) {
  const responses = Object.fromEntries((detail.responses || [])
    .filter((r) => r.round === detail.round && r.state === 'submitted')
    .map((r) => [r.stage, r]));
  if (!responses.employee || !responses.manager) return null;
  const rows = comparisonRows(detail.questions);
  const stages = ['employee', 'manager'];
  return <section aria-label="Completed assessment comparison" className="min-w-0 overflow-hidden rounded-xl border border-slate-200 bg-white">
    <div className="bg-blue-900 p-5 text-white">
      <h3 className="text-lg font-bold">Ready for HR Review</h3>
      <p className="text-sm">Both submissions are complete. Read-only comparison · Round {detail.round}</p>
    </div>
    <div className="grid min-w-0 grid-cols-1 md:grid-cols-2">
      {stages.map((stage) => <header key={stage} className="hidden min-w-0 border-b border-slate-200 bg-blue-50 p-4 md:block md:p-5">
        <h4 className="font-bold text-blue-950">{stage === 'employee' ? 'SELF-ASSESSMENT' : 'MANAGER ASSESSMENT'}</h4>
        <p className="mt-2 text-sm">Submitted {formatDate(responses[stage].submitted_at, detail.cycle.timezone)}</p>
      </header>)}
    </div>
    {rows.map((row, index) => <div key={`question-${index}`} data-comparison-row="question" className="grid min-w-0 grid-cols-1 border-b border-slate-200 md:grid-cols-2">
      {stages.map((stage) => <div key={stage} className="min-w-0 border-slate-200 first:border-b md:first:border-b-0 md:first:border-r">
        <p className="px-4 pt-3 text-xs font-bold uppercase text-blue-900 md:hidden">{stage === 'employee' ? 'Self-assessment' : 'Manager assessment'}</p>
        <QuestionCell question={row[stage]} response={responses[stage]} />
      </div>)}
    </div>)}
    {detail.goals.map((goal) => <div key={goal.id} data-comparison-row="goal" className="grid min-w-0 grid-cols-1 border-b border-slate-200 last:border-b-0 md:grid-cols-2">
      {stages.map((stage) => <div key={stage} className="min-w-0 border-slate-200 first:border-b md:first:border-b-0 md:first:border-r">
        <p className="px-4 pt-3 text-xs font-bold uppercase text-blue-900 md:hidden">{stage === 'employee' ? 'Self-assessment' : 'Manager assessment'}</p>
        <GoalCell goal={goal} response={responses[stage]} />
      </div>)}
    </div>)}
  </section>;
}
