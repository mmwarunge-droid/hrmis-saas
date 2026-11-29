import { render, screen, fireEvent } from '@testing-library/react';
import QuestionInput from '../components/performance/QuestionInput';
import GoalProgress from '../components/goals/GoalProgress';

test('qualitative goals display unscored rather than a misleading zero percent', () => {
  render(<GoalProgress goal={{ progress_percent: null, target_value: null, current_value: null, unit: 'outcome' }} />);
  expect(screen.getByText('Qualitative — not scored')).toBeInTheDocument();
  expect(screen.queryByText('0%')).not.toBeInTheDocument();
});
test('legacy progress still renders numeric achievement', () => {
  render(<GoalProgress goal={{ progress_percent: 42, target_value: 100, current_value: 42, unit: '%' }} />);
  expect(screen.getByText('42%')).toBeInTheDocument();
});
test('yes/no false is a real answer and zero numeric input is retained', () => {
  const change = vi.fn();
  const { rerender } = render(<QuestionInput question={{ id: 'a', type: 'yes_no', label: 'Achieved?' }} value={false} onChange={change} />);
  expect(screen.getByLabelText('Achieved?')).toHaveValue('false');
  rerender(<QuestionInput question={{ id: 'a', type: 'numeric', label: 'Actual' }} value={0} onChange={change} />);
  expect(screen.getByLabelText('Actual')).toHaveValue(0);
});
test('multiple choice toggles only permitted options', () => {
  const change = vi.fn();
  render(<QuestionInput question={{ id: 'a', type: 'multiple_choice', label: 'Skills', options: ['Writing', 'Planning'] }} value={['Writing']} onChange={change} />);
  fireEvent.click(screen.getByLabelText('Planning'));
  expect(change).toHaveBeenCalledWith(['Writing', 'Planning']);
});
test('submitted response renders text without editable inputs', () => {
  render(<QuestionInput question={{ id: 'a', type: 'long_text', label: 'Feedback' }} value={'<script>private</script>'} readOnly />);
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  expect(screen.getByText('<script>private</script>')).toBeInTheDocument();
});
