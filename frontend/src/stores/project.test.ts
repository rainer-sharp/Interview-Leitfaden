import { describe, expect, it } from 'vitest'
import { pickProject, routeAfterProjectSwitch } from './project'

describe('pickProject', () => {
  const list = [{ id: 4 }, { id: 2 }, { id: 9 }]

  it('behält ein gemerktes Projekt, das es noch gibt', () => {
    expect(pickProject(list, 9)).toBe(9)
  })

  it('nimmt sonst das älteste', () => {
    expect(pickProject(list, 7)).toBe(2)
    expect(pickProject(list, null)).toBe(2)
  })

  it('ohne Projekte keins', () => {
    expect(pickProject([], 3)).toBeNull()
  })
})

describe('routeAfterProjectSwitch', () => {
  it('verlässt Seiten des alten Projekts', () => {
    expect(routeAfterProjectSwitch('/gruppen/3', 7)).toBe('/')
    expect(routeAfterProjectSwitch('/gruppen/3/import', 7)).toBe('/')
    expect(routeAfterProjectSwitch('/kataloge/12', 7)).toBe('/')
    expect(routeAfterProjectSwitch('/projekte/2', 7)).toBe('/projekte/7')
  })

  it('bleibt auf Übersichten, die selbst nachladen', () => {
    for (const path of ['/', '/interviews', '/interviews/neu', '/projekte', '/einstellungen']) {
      expect(routeAfterProjectSwitch(path, 7)).toBeNull()
    }
  })
})
