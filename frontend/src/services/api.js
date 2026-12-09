const API_BASE_URL = 'http://localhost:8000/api/v1';

export const fetchJobs = async () => {
  const response = await fetch(`${API_BASE_URL}/jobs?limit=30`);
  if (!response.ok) throw new Error('Failed to fetch jobs');
  return response.json();
};

export const fetchWorkers = async () => {
  const response = await fetch(`${API_BASE_URL}/workers`);
  if (!response.ok) throw new Error('Failed to fetch workers');
  return response.json();
};

export const fetchQueuedJobs = async () => {
  const response = await fetch(`${API_BASE_URL}/jobs/queue`);
  if (!response.ok) throw new Error('Failed to fetch priority queue');
  return response.json();
};
