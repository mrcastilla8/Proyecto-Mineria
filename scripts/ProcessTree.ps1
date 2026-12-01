function Get-ProjectProcessTree($Record) {
  $rootProcess = Get-Process -Id $Record.Id -ErrorAction SilentlyContinue
  if (!$rootProcess) { return @() }
  if ($rootProcess.StartTime.ToUniversalTime().Ticks -ne ([datetime]$Record.Started).ToUniversalTime().Ticks) { throw 'PID reutilizado: no se operará sobre ese proceso' }
  $queue = [Collections.Generic.Queue[int]]::new()
  $queue.Enqueue($rootProcess.Id)
  $result = @()
  while ($queue.Count -gt 0) {
    $currentId = $queue.Dequeue()
    $current = Get-Process -Id $currentId -ErrorAction SilentlyContinue
    if (!$current) { continue }
    $result += @{Id=$current.Id; Started=$current.StartTime.ToUniversalTime(); Process=$current}
    foreach ($child in @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$currentId")) {
      if ($child.CreationDate.ToUniversalTime() -ge $rootProcess.StartTime.ToUniversalTime()) { $queue.Enqueue([int]$child.ProcessId) }
    }
  }
  return $result
}
