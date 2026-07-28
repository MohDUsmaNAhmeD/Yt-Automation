export const API_BASE = '/api/projects';

export async function startProject(script: string, audioFile?: File) {
  const formData = new FormData();
  formData.append('script', script);
  if (audioFile) {
    formData.append('audio', audioFile);
  }

  const response = await fetch(API_BASE + '/start', {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw new Error('Failed to start project');
  }

  return await response.json();
}

export async function checkStatus(projectId: string) {
  const response = await fetch(API_BASE + '/' + projectId + '/status');
  if (!response.ok) {
    throw new Error('Failed to fetch status');
  }
  return await response.json();
}
