'use client'

import { useParams } from 'next/navigation'
import { DisplayCell, InlineCellEditor } from '@/features/tables/components/table-detail-cells'
import { TableDetailDialog } from '@/features/tables/components/table-detail-dialog'
import { TableColumnConfigDrawer, TableRowDrawer } from '@/features/tables/components/table-detail-drawers'
import { TableEnrichmentDrawer } from '@/features/tables/components/table-detail-enrichment'
import { TableDetailHeader } from '@/features/tables/components/table-detail-header'
import { TableDetailGrid } from '@/features/tables/components/table-detail-grid'
import { TableDetailToolbar } from '@/features/tables/components/table-detail-toolbar'
import { useTableDetailController } from '@/features/tables/hooks/use-table-detail-controller'
import './page.css'

export default function TableDetailPage() {
  const params = useParams<{ tableId: string }>()
  const tableId = decodeURIComponent(params.tableId)
  const c = useTableDetailController(tableId)

  return (
    <main className="qtPage" onClick={c.onPageClick}>
      <TableDetailHeader
        busy={c.busy}
        columnCount={c.columns.length}
        fileInputRef={c.fileInputRef}
        handleAddColumn={c.handleAddColumn}
        handleCsvChange={c.handleCsvChange}
        newColumnName={c.newColumnName}
        newColumnOpen={c.newColumnOpen}
        newColumnPickerAnchor={c.newColumnPickerAnchor}
        newColumnRequired={c.newColumnRequired}
        newColumnType={c.newColumnType}
        newColumnUnique={c.newColumnUnique}
        onExportCsv={c.onExportCsv}
        openColumnComposer={c.openColumnComposer}
        openEnrichmentPicker={c.openEnrichmentPicker}
        setNewColumnName={c.setNewColumnName}
        setNewColumnOpen={c.setNewColumnOpen}
        setNewColumnPosition={c.setNewColumnPosition}
        setNewColumnRequired={c.setNewColumnRequired}
        setNewColumnType={c.setNewColumnType}
        setNewColumnUnique={c.setNewColumnUnique}
        table={c.table}
        toggleColumnTypePicker={c.toggleColumnTypePicker}
      />
      <TableDetailToolbar
        columns={c.columns}
        filterColumn={c.filterColumn}
        filterOpen={c.filterOpen}
        filterOperator={c.filterOperator}
        filterValue={c.filterValue}
        findOpen={c.findOpen}
        findText={c.findText}
        loadEverything={c.loadEverything}
        loadRowsOnly={c.loadRowsOnly}
        setFilterColumn={c.setFilterColumn}
        setFilterOpen={c.setFilterOpen}
        setFilterOperator={c.setFilterOperator}
        setFilterValue={c.setFilterValue}
        setFindOpen={c.setFindOpen}
        setFindText={c.setFindText}
        setSortColumn={c.setSortColumn}
        setSortDirection={c.setSortDirection}
        sortColumn={c.sortColumn}
        sortDirection={c.sortDirection}
      />
      <TableDetailGrid
        allSelected={c.allSelected}
        busy={c.busy}
        cellEditor={c.cellEditor}
        columnMenu={c.columnMenu}
        columns={c.columns}
        columnWidths={c.columnWidths}
        displayRows={c.displayRows}
        handleAddRow={c.handleAddRow}
        handleCellActivate={c.handleCellActivate}
        handleDuplicateRows={c.handleDuplicateRows}
        handleMoveColumn={c.handleMoveColumn}
        handleSavedRow={c.handleSavedRow}
        handleTogglePin={c.handleTogglePin}
        loading={c.loading}
        newColumnPickerAnchor={c.newColumnPickerAnchor}
        openColumnComposer={c.openColumnComposer}
        openColumnEditor={c.openColumnEditor}
        openEnrichmentPicker={c.openEnrichmentPicker}
        requestDeleteColumn={c.requestDeleteColumn}
        requestDeleteRows={c.requestDeleteRows}
        selectedRows={c.selectedRows}
        setCellEditor={c.setCellEditor}
        setColumnMenu={c.setColumnMenu}
        setSelectedRows={c.setSelectedRows}
        setSortColumn={c.setSortColumn}
        setSortDirection={c.setSortDirection}
        startResize={c.startResize}
        table={c.table}
        toggleColumnTypePicker={c.toggleColumnTypePicker}
        toggleRow={c.toggleRow}
      />
      {c.editingColumn ? (
        <TableColumnConfigDrawer
          busy={c.busy}
          columnEditorName={c.columnEditorName}
          columnEditorRequired={c.columnEditorRequired}
          columnEditorType={c.columnEditorType}
          columnEditorUnique={c.columnEditorUnique}
          handleSaveColumnEditor={c.handleSaveColumnEditor}
          setColumnEditorName={c.setColumnEditorName}
          setColumnEditorRequired={c.setColumnEditorRequired}
          setColumnEditorType={c.setColumnEditorType}
          setColumnEditorUnique={c.setColumnEditorUnique}
          setEditingColumn={c.setEditingColumn}
        />
      ) : null}

      {c.activeRow && c.table && (
        <TableRowDrawer
          activeRow={c.activeRow}
          columns={c.columns}
          handleDrawerCellSave={c.handleDrawerCellSave}
          handleDuplicateRows={c.handleDuplicateRows}
          requestDeleteRows={c.requestDeleteRows}
          rowDrawerError={c.rowDrawerError}
          setActiveRow={c.setActiveRow}
          setRowDrawerError={c.setRowDrawerError}
        />
      )}
      {c.enrichmentOpen ? (
        <TableEnrichmentDrawer
          busy={c.busy}
          chooseEnrichment={c.chooseEnrichment}
          columns={c.columns}
          enrichmentColumnName={c.enrichmentColumnName}
          enrichmentColumnType={c.enrichmentColumnType}
          enrichmentInputs={c.enrichmentInputs}
          enrichmentSearch={c.enrichmentSearch}
          handleCreateEnrichmentColumn={c.handleCreateEnrichmentColumn}
          selectedEnrichment={c.selectedEnrichment}
          setEnrichmentColumnName={c.setEnrichmentColumnName}
          setEnrichmentColumnType={c.setEnrichmentColumnType}
          setEnrichmentInputs={c.setEnrichmentInputs}
          setEnrichmentOpen={c.setEnrichmentOpen}
          setEnrichmentSearch={c.setEnrichmentSearch}
          setSelectedEnrichment={c.setSelectedEnrichment}
        />
      ) : null}
      {c.dialog ? (
        <TableDetailDialog
          confirmDialogAction={c.confirmDialogAction}
          dialog={c.dialog}
          dialogBusy={c.dialogBusy}
          dialogValue={c.dialogValue}
          setDialog={c.setDialog}
          setDialogValue={c.setDialogValue}
        />
      ) : null}
    </main>
  )
}
