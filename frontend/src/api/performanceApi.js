import apiClient from './apiClient';
export const performanceApi = {
  assignments: (params = {}) => apiClient.get('/performance/assignments', { params }),
  detail: (id) => apiClient.get(`/performance/assignments/${id}`),
  respond: (id, stage, action, payload) => apiClient.post(`/performance/assignments/${id}/${stage}/${action}`, payload),
  assignmentAction: (id, action, payload) => apiClient.post(`/performance/assignments/${id}/${action}`, payload),
  templates: () => apiClient.get('/performance/templates'),
  createTemplate: (payload) => apiClient.post('/performance/templates', payload),
  templateAction: (id, action, payload) => apiClient.post(`/performance/templates/${id}/${action}`, payload),
  cycles: () => apiClient.get('/performance/cycles'),
  createCycle: (payload) => apiClient.post('/performance/cycles', payload),
  cycleAction: (id, action, payload) => apiClient.post(`/performance/cycles/${id}/${action}`, payload),
  summary: (params = {}) => apiClient.get('/performance/summary', { params }),
};
