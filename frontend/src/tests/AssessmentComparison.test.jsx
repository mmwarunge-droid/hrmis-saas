import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import AssessmentComparison, { comparisonRows } from '../components/performance/AssessmentComparison';
const questions = [
  { id: 'self', section: 'employee', type: 'long_text', label: 'Evidence' },
  { id: 'manager', section: 'manager', type: 'long_text', label: 'Evidence' },
  { id: 'extra', section: 'manager', type: 'rating', label: 'Rating' },
];
const detail = { round: 1, cycle: { timezone: 'UTC' }, questions, goals: [{ id: 'g', title: 'Quality KPI', target_value: 10 }],
  responses: ['employee', 'manager'].map((stage) => ({ stage, round: 1, state: 'submitted', submitted_at: '2026-01-01T00:00:00Z', answers: { self: 'Employee evidence', manager: 'Manager evidence', extra: 4 }, goal_outcomes: { g: { actual: 12, commentary: 'Target exceeded' } } })) };
describe('completed comparison', () => {
  it('aligns corresponding questions without pairing unrelated ones', () => {
    expect(comparisonRows(questions)).toEqual([{ employee: questions[0], manager: questions[1] }, { manager: questions[2] }]);
  });
  it('renders submitted evidence and frozen KPI results read-only', () => {
    const { container } = render(<AssessmentComparison detail={detail} />);
    expect(screen.getByText('Ready for HR Review')).toBeInTheDocument();
    expect(screen.getByText('Employee evidence')).toBeInTheDocument();
    expect(screen.getByText('Manager evidence')).toBeInTheDocument();
    expect(screen.getAllByText('Quality KPI')).toHaveLength(2);
    expect(container.querySelectorAll('[data-comparison-row="question"]')).toHaveLength(2);
    expect(container.querySelectorAll('[data-comparison-row="goal"]')).toHaveLength(1);
    for (const row of container.querySelectorAll('[data-comparison-row]')) {
      expect(row.children).toHaveLength(2);
    }
    expect(container.querySelector('input,textarea,select,button')).toBeNull();
  });
  it('never treats a draft or previous-round response as completed', () => {
    const { container, rerender } = render(<AssessmentComparison detail={{ ...detail, responses: [detail.responses[0], { ...detail.responses[1], state: 'draft' }] }} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<AssessmentComparison detail={{ ...detail, round: 2 }} />);
    expect(container).toBeEmptyDOMElement();
  });
});
