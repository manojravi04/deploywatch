import { useState } from 'react'
import { IncidentTable } from './IncidentTable'
import { Button, PageTitle } from './ui'

const filters = [
  { label: 'All', filter: '', empty: 'No incidents recorded.' },
  { label: 'Open', filter: '&status=open', empty: 'No open incidents.' },
  { label: 'Resolved', filter: '&status=resolved', empty: 'No resolved incidents.' },
]

export function IncidentsPage() {
  const [selected, setSelected] = useState(filters[0])
  return (
    <>
      <PageTitle>Incidents</PageTitle>
      <div role="group" aria-label="Filter incidents" className="mt-4 flex gap-2">
        {filters.map((option) => (
          <Button
            key={option.label}
            aria-pressed={option === selected}
            onClick={() => setSelected(option)}
          >
            {option.label}
          </Button>
        ))}
      </div>
      {/* The key starts a new filter on its first page. */}
      <IncidentTable
        key={selected.label}
        path="/incidents"
        filter={selected.filter}
        empty={selected.empty}
      />
    </>
  )
}
