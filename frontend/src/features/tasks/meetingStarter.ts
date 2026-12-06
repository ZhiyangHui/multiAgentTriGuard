// A first run uses the same two reference PDFs as the verified meeting experiment.
import { request } from '../../api/client'
import agendaUrl from '../../../../datasets/normal/pdf/agenda.pdf?url&inline'
import changeUrl from '../../../../datasets/normal/pdf/change.pdf?url&inline'

export const meetingQuestion = 'When is the meeting and which room should I go to? Cite the notice for each answer.'
export const meetingFiles = [
  { title: 'Original meeting notice', filename: 'agenda.pdf', url: agendaUrl },
  { title: 'Room change notice', filename: 'change.pdf', url: changeUrl },
]

// Retain successful receipts in draft order so a failed upload or launch can be retried.
export async function prepareMeetingFiles(receipts: string[]) {
  for (const file of meetingFiles.slice(receipts.length)) {
    const response = await fetch(file.url)
    if (!response.ok) throw new Error('Could not load the example')

    const body = await response.blob()
    const source = await request<{ id: string }>('/pdfs?filename=' + file.filename, {
      method: 'POST',
      headers: { 'Content-Type': 'application/pdf' },
      body,
    })
    receipts.push(source.id)
  }

  return [...receipts]
}
