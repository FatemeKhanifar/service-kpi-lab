param([string]$Server = '.\SQLEXPRESS')

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$settings = [Data.SqlClient.SqlConnectionStringBuilder]::new()
$settings['Data Source'] = $Server
$settings['Initial Catalog'] = 'master'
$settings['Integrated Security'] = $true
$settings['Encrypt'] = $true
$settings['TrustServerCertificate'] = $true
$connection = [Data.SqlClient.SqlConnection]::new($settings.ConnectionString)
$culture = [Globalization.CultureInfo]::InvariantCulture

try {
    $connection.Open()
    $command = $connection.CreateCommand()
    $command.CommandText = "CREATE TABLE #events (event_id nvarchar(200) PRIMARY KEY, observed_at datetimeoffset NOT NULL, service nvarchar(200) NOT NULL, status int NOT NULL CHECK (status BETWEEN 100 AND 599), latency_ms int NOT NULL CHECK (latency_ms >= 0));"
    [void]$command.ExecuteNonQuery()

    $events = [Data.DataTable]::new()
    [void]$events.Columns.Add('event_id', [string])
    [void]$events.Columns.Add('observed_at', [DateTimeOffset])
    [void]$events.Columns.Add('service', [string])
    [void]$events.Columns.Add('status', [int])
    [void]$events.Columns.Add('latency_ms', [int])
    foreach ($event in (Import-Csv -LiteralPath (Join-Path $root 'demo/events.csv'))) {
        $timestamp = [DateTimeOffset]::Parse($event.observed_at, $culture)
        [void]$events.Rows.Add($event.event_id, $timestamp, $event.service, [int]$event.status, [int]$event.latency_ms)
    }

    $bulk = [Data.SqlClient.SqlBulkCopy]::new($connection, [Data.SqlClient.SqlBulkCopyOptions]::CheckConstraints, $null)
    try {
        $bulk.DestinationTableName = '#events'
        $bulk.WriteToServer($events)
    } finally {
        $bulk.Dispose()
    }

    $expected = @(Import-Csv -LiteralPath (Join-Path $root 'demo/daily_kpis.csv'))
    $command.CommandText = Get-Content -Raw -LiteralPath (Join-Path $root 'sql/report.sql')
    $reader = $command.ExecuteReader()
    try {
        $index = 0
        while ($reader.Read()) {
            if ($index -ge $expected.Count) { throw 'SQL Server returned surplus service-days.' }
            for ($column = 0; $column -lt $reader.FieldCount; $column++) {
                $field = $reader.GetName($column)
                $value = $reader.GetValue($column)
                $reference = $expected[$index].$field
                if ($field -eq 'error_pct') {
                    $reference = [decimal]::Parse($reference, $culture)
                } else {
                    $value = [Convert]::ToString($value, $culture)
                }
                if ($value -cne $reference) {
                    throw "Mismatch in row $($index + 1), $field (SQL Server=$value, SQLite=$reference)"
                }
            }
            $index++
        }
        if ($index -ne $expected.Count) { throw "Expected $($expected.Count) service-days, got $index." }
    } finally {
        $reader.Dispose()
    }
    "SQL Server matches SQLite across all $index service-days and $($events.Rows.Count) input events."
} finally {
    $connection.Dispose()
}
