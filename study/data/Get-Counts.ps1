param([Parameter(Mandatory)][string]$Out)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $Out) {throw 'Choose a fresh folder so frozen data cannot be overwritten.'}
New-Item -Path $Out -ItemType Directory | Out-Null
function Get-CrossingCounts([string]$Name,[string]$Select,[string]$Where,[string]$Group,[string]$Order) {
    $url = 'https://data.ny.gov/resource/ebfx-2m7v.csv?$select=' +
        [uri]::EscapeDataString($Select) + '&$where=' + [uri]::EscapeDataString($Where) +
        '&$group=' + [uri]::EscapeDataString($Group) + '&$order=' + [uri]::EscapeDataString($Order) + '&$limit=10000'
    $file = Join-Path $Out $Name
    curl.exe --fail-with-body -sSL --retry 2 --max-time 100 -o $file $url
    if ($LASTEXITCODE -ne 0) {throw "Download error $Name"}
    Get-FileHash -LiteralPath $file | Format-List
}
$basic = "facility_id in ('27','28') AND date"
$s = 'date,hour,facility_id,facility,direction,sum(traffic_count) as vehicles,count(*) as records'
$g = 'date,hour,facility_id,facility,direction'
$o = 'date,hour,facility_id,direction'
$c = 'facility_id,direction,sum(traffic_count) as total,count(*) as records'
$d = 'facility_id,direction'
Get-CrossingCounts 'mta-hourly.csv' $s "$basic >= '2025-09-01T00:00:00.000' AND date < '2025-11-01T00:00:00.000'" $g $o
Get-CrossingCounts 'mta-check.csv' $c "$basic between '2025-10-01T00:00:00.000' and '2025-10-31T23:59:59.000' AND hour in (8,17)" $d $d
$nov = "$basic >= '2025-11-01T00:00:00.000' AND date < '2025-12-01T00:00:00.000' AND hour in (8,17)"
Get-CrossingCounts 'nov-hourly.csv' $s $nov $g $o
Get-CrossingCounts 'nov-check.csv' $c $nov $d $d
$where = "yr = 2025 and requestid = '38963' and segmentid in ('142655','142657')"
$nyc = 'https://data.cityofnewyork.us/resource/7ym2-wayt.csv?$select=' +
    'requestid,yr,m,d,hh,mm,vol,segmentid,wktgeom,street,fromst,tost,direction' +
    '&$where=' + [uri]::EscapeDataString($where) + '&$order=segmentid,yr,m,d,hh,mm,direction&$limit=5000'
$bqe = Join-Path $Out 'bqe.csv'
curl.exe --fail-with-body -sSL --retry 2 --max-time 100 -o $bqe $nyc
if ($LASTEXITCODE -ne 0) {throw 'NYC DOT download failed'}
Get-FileHash -LiteralPath $bqe | Format-List
$select='toll_date,hour_of_day,minute_of_hour,detection_group,sum(crz_entries) as entries,sum(excluded_roadway_entries) as excluded,count(*) as records'
$group='toll_date,hour_of_day,minute_of_hour,detection_group'
$filter="toll_date >= '2025-11-01T00:00:00.000' and toll_date < '2025-12-01T00:00:00.000' and hour_of_day in (8,17) and detection_group in ('Hugh L. Carey Tunnel','Queens Midtown Tunnel')"
$crz='https://data.ny.gov/resource/t6yz-b64h.csv?$select=' + [uri]::EscapeDataString($select) + '&$where=' + [uri]::EscapeDataString($filter) + '&$group=' + [uri]::EscapeDataString($group) + '&$order=' + [uri]::EscapeDataString($group) + '&$limit=2000'
$ten = Join-Path $Out 'nov-ten.csv'
curl.exe --fail-with-body -sSL --retry 2 --max-time 100 -o $ten $crz
if ($LASTEXITCODE -ne 0) {throw 'MTA ten-minute series download failed'}
Get-FileHash -LiteralPath $ten | Format-List
