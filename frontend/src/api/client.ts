import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000/api/v1';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
});

export const createJob = async (formData: FormData) => {
  const response = await apiClient.post('/jobs/', formData);
  return response.data;
};

export const getJobStatus = async (jobId: string) => {
  const response = await apiClient.get(`/jobs/${jobId}`);
  return response.data;
};

export const getReport = async (jobId: string) => {
  const response = await apiClient.get(`/reports/${jobId}`);
  return response.data;
};

export const getProfiles = async () => {
  const response = await apiClient.get('/profiles/');
  return response.data;
};