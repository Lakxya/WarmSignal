import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { WarmSignalProvider } from '../context/WarmSignalContext'
import { AppRoutes } from '../App'

function renderAt(initialPath = '/') {
  return render(
    <WarmSignalProvider>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRoutes />
      </MemoryRouter>
    </WarmSignalProvider>
  )
}

describe('WarmSignal Frontend MVP', () => {
  it('renders the landing page and allows entering the Requester workspace with role-isolated navigation', () => {
    renderAt('/')
    expect(screen.getByText(/Winter relief that never/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Enter as Asha Shelter Collective/i }))

    expect(screen.getByRole('heading', { name: /Requester Dashboard/i })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: /Requester navigation/i })
    expect(nav).toHaveTextContent('Create Request')
    expect(nav).toHaveTextContent('Request History')
    expect(nav).not.toHaveTextContent('Inventory Management')
    expect(nav).not.toHaveTextContent('Delivery Offers')
  })

  it('omits requester and volunteer actions from Organisation Coordinator navigation', () => {
    renderAt('/')
    fireEvent.click(screen.getByRole('button', { name: /Enter as Winter Relief Bhopal/i }))

    expect(screen.getByRole('heading', { name: /Organisation Dashboard/i })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: /Organisation navigation/i })
    expect(nav).toHaveTextContent('Incoming & Approvals')
    expect(nav).toHaveTextContent('Inventory Management')
    expect(nav).toHaveTextContent('Dispatch & Interventions')
    expect(nav).not.toHaveTextContent('Create Request')
    expect(nav).not.toHaveTextContent('Delivery Offers')
  })

  it('omits requester and organisation actions from Volunteer navigation and shows 15-min offer', () => {
    renderAt('/')
    fireEvent.click(screen.getByRole('button', { name: /Enter as Rohan Verma/i }))

    expect(screen.getByRole('heading', { name: /Volunteer Dashboard/i })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: /Volunteer navigation/i })
    expect(nav).toHaveTextContent('Delivery Offers')
    expect(nav).toHaveTextContent('Delivery History')
    expect(nav).not.toHaveTextContent('Inventory Management')
    expect(nav).not.toHaveTextContent('Create Request')
    expect(screen.getByRole('button', { name: /Accept Offer/i })).toBeInTheDocument()
  })

  it('enforces the 3-attempt limit and exposes coordinator release in Dispatch Control', () => {
    renderAt('/')
    fireEvent.click(screen.getByRole('button', { name: /Enter as Winter Relief Bhopal/i }))
    fireEvent.click(screen.getByRole('link', { name: /Dispatch & Interventions/i }))

    expect(screen.getByText(/Three-attempt cap reached/i)).toBeInTheDocument()
    expect(screen.getByText(/Attempt 3 of 3/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Release Reservation \(15 units\)/i })).toBeInTheDocument()
  })

  it('validates quantity bounds (1-100) on Create Emergency Resource Request form', () => {
    renderAt('/')
    fireEvent.click(screen.getByRole('button', { name: /Enter as Asha Shelter Collective/i }))
    fireEvent.click(screen.getByRole('link', { name: /Create Request/i }))

    const qtyInput = screen.getByLabelText(/Quantity/i)
    fireEvent.change(qtyInput, { target: { value: '150' } })
    fireEvent.click(screen.getByRole('button', { name: /Submit Emergency Request/i }))

    expect(screen.getByText(/Quantity must be between 1 and 100/i)).toBeInTheDocument()
  })

  it('validates login and registration UI forms cleanly', () => {
    renderAt('/login')
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: '123' } })
    fireEvent.click(screen.getByRole('button', { name: /Sign in \(Demo Session\)/i }))
    expect(screen.getByText(/Enter at least 6 characters/i)).toBeInTheDocument()

    renderAt('/register')
    fireEvent.click(screen.getByRole('button', { name: /Create Demo Profile/i }))
    expect(screen.getByText(/Display name is required/i)).toBeInTheDocument()
  })
})
