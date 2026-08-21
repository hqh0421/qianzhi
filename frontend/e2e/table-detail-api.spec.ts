import { expect, test } from '@playwright/test'
import * as facade from '../features/tables/api/table-detail'
import * as tables from '../lib/tables'

test('table detail API facade preserves the existing transport function identities', () => {
  expect(facade.getTable).toBe(tables.getTable)
  expect(facade.queryRows).toBe(tables.queryRows)
  expect(facade.updateTable).toBe(tables.updateTable)
  expect(facade.addColumn).toBe(tables.addColumn)
  expect(facade.updateColumn).toBe(tables.updateColumn)
  expect(facade.deleteColumn).toBe(tables.deleteColumn)
  expect(facade.insertRow).toBe(tables.insertRow)
  expect(facade.updateRow).toBe(tables.updateRow)
  expect(facade.deleteRow).toBe(tables.deleteRow)
  expect(facade.deleteRowsByFilter).toBe(tables.deleteRowsByFilter)
  expect(facade.importCsvIntoTable).toBe(tables.importCsvIntoTable)
  expect(facade.downloadTableCsv).toBe(tables.downloadTableCsv)
})
