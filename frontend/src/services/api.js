const API_BASE_URL = 'http://localhost:8000/api/v1';

export const fetchJobs = async () => {
<<<<<<< HEAD
  const response = await fetch(`${API_BASE_URL}/jobs?limit=20`);
=======
  const response = await fetch(`${API_BASE_URL}/jobs?limit=30`);
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
  if (!response.ok) throw new Error('Failed to fetch jobs');
  return response.json();
};

export const fetchWorkers = async () => {
  const response = await fetch(`${API_BASE_URL}/workers`);
  if (!response.ok) throw new Error('Failed to fetch workers');
  return response.json();
};
<<<<<<< HEAD
=======

export const fetchQueuedJobs = async () => {
  const response = await fetch(`${API_BASE_URL}/jobs/queue`);
  if (!response.ok) throw new Error('Failed to fetch priority queue');
  return response.json();
};
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
