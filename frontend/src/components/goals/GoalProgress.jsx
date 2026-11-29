export function goalProgressLabel(goal) {
  return goal.progress_percent == null ? 'Qualitative — not scored' : `${Math.round(goal.progress_percent)}%`;
}
export default function GoalProgress({ goal }) {
  return <div className="min-w-36"><div className="flex flex-wrap justify-between gap-2 text-xs"><span className="font-semibold text-slate-700">{goalProgressLabel(goal)}</span><span>Actual: {goal.current_value ?? 'Not scored'} · Target: {goal.target_value ?? 'Qualitative'} {goal.unit}</span></div>{goal.progress_percent != null && <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-blue-600" style={{ width: `${Math.min(100, Math.max(0, goal.progress_percent))}%` }} /></div>}</div>;
}
