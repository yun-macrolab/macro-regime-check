<#
.SYNOPSIS
  Evening AI summary layer: run it now, or register / remove the weekday scheduled task.
  Also the morning dispatch: start the morning edition from this PC, or register / remove its own task.

.DESCRIPTION
  Register the copy of this script that lives INSIDE the publish-only folder - a clone or worktree of the
  public repository that is used for nothing else. The task action stores that folder (-RepoDir) and the
  path of the copy inside it, and evening_llm.py moves that folder to the tip of origin/main before it works,
  so the task always runs the code that is on main.

    Evening-Summary.ps1 -Schedule -RepoDir <folder> [-At 17:45] [-Late 23:30] [-Morning 07:30]
                                                                  register task MacroEveningSummary
    Evening-Summary.ps1 -Unschedule                               remove the task
    Evening-Summary.ps1 -Yes -RepoDir <folder>                    run now: evening_llm.py run --repo-dir <folder> --dispatch

  The task has three triggers. GitHub's own scheduled collection can run hours late and recompute the same
  edition, so one run at 17:45 would leave the last edition of the day without sentences:
    Mon-Fri -At       start the rules edition (if it is due) and write the sentences
    Mon-Fri -Late     follow an edition that was recomputed in the evening
    Tue-Sat -Morning  follow an edition that was recomputed overnight
  Every run passes --dispatch, but evening_llm.py starts the rules workflow only when it is due: the edition
  date is a weekday, it is after 17:30 KST, that edition is not up yet, and the edition is not withdrawn.
  A missed run that starts late (next morning, Saturday) therefore never publishes an edition of its own.
  When nothing changed since the last run, no post is read and Claude is not called.

  Morning edition (a SECOND, separate task - 2026-12-04). GitHub's own morning schedule (UTC Mon-Fri 22:17 = 07:17 here)
  can start many hours late, while a run started by hand starts at once. So this PC starts it first:

    Evening-Summary.ps1 -ScheduleMorning -RepoDir <folder> [-MorningAt 07:25]
                                                                  register task MacroMorningDispatch (Tue-Sat, 5-minute limit)
    Evening-Summary.ps1 -UnscheduleMorning                        remove that task only (the evening task is untouched)
    Evening-Summary.ps1 -MorningDispatch -RepoDir <folder>        run now: scripts\morning_dispatch.py --repo-dir <folder>

  morning_dispatch.py reads main's data/status.json with gh and starts daily.yml with source=pc only when the edition
  of this slot is not there yet; the late GitHub run then skips itself. It adds one line per run to
  %USERPROFILE%\.macro-notes\morning-dispatch.log (code, slot date and run number only). When it exits non-zero
  a short note is left in %USERPROFILE%\.macro-notes\morning-dispatch-error.txt; it is removed on success.
  Registering or removing it never changes the evening task above, and the evening task never runs it.

  The repository variable EVENING_ENABLED is read first. If it is not "true" nothing is started, read or
  asked (sentences that are already up are replaced by an empty layer). Taking the evening edition down
  for good: switch the variable off AND run -Unschedule.
  -Unschedule ALSO STOPS THE FED PEOPLE REMARK PUBLISHER below, takedowns included: a remark the operator
  marks N in the private log would then stay on people.html. To stop only the evening edition, switch
  EVENING_ENABLED off and keep the task - the people step runs regardless of the switch. To stop both,
  first delete data/people_remarks.json and scripts/people_push.py on main, then run -Unschedule.

  The run is hidden (no console window) and its exit code is passed on:
    0  published, or nothing to do (also when the switch is off)
    2  the summary layer was not published (the rules edition is untouched)
    1  unexpected failure
  On failure a short note is left in %USERPROFILE%\.macro-notes\evening-summary-error.txt; it is removed on success.
  Each run adds one or two lines to %USERPROFILE%\.macro-notes\evening-summary.log (counts, dates and codes only).

  The publish-only folder also needs the local .blind_patterns file (it is not in git): the pre-publish check
  refuses to commit without it.

  Fed people remarks: BEFORE the evening run a SEPARATE step runs scripts\people_push.py with the same Python
  and PATH (--repo-dir <folder> --source %USERPROFILE%\.macro-notes\people-remarks.json). It publishes only
  data/people_remarks.json (the automatic classification written by the private pipeline), runs whether
  EVENING_ENABLED is on or off (people_push.py moves the folder to origin/main itself), never changes the
  exit code or the error file above, and is skipped quietly while the folder does not hold that script yet.
  It goes first because its sync undoes what an interrupted earlier run of either publisher left behind
  (its own file and the evening one) and it restores its file whenever it stops - so a people run that was
  killed half way (shutdown, the 40-minute limit) never makes the evening publish stop as "dirty".
  It adds one line per run to %USERPROFILE%\.macro-notes\people-push.log (codes and counts only).

  Valuation-house weekly reports: BEFORE the people step another SEPARATE step runs scripts\fi_weekly.py with the
  same Python and PATH (--repo-dir <folder>). It fetches the latest weekly report of KIS (bond.co.kr) and KAP
  (koreaap.com) only when one is due, writes an AI summary of each (claude with every tool off, as above) and KIS
  numbers, and publishes only data/fi_weekly.json. It reads the repository variable FI_WEEKLY_OFF (takedown:
  kis, kap or all), runs whether EVENING_ENABLED is on or off, never changes the exit code or the error file above,
  and is skipped quietly while the folder does not hold that script yet. It goes first because the other two syncs
  do not know its file: its own sync (done before it reads the switch) undoes what an interrupted earlier run of
  any of the three left behind. It gets at most 15 minutes; if it is still running it is stopped and run once more
  with --tidy (at most 2 minutes), which only puts its file back, so the people and evening steps never find the
  folder dirty because of it. It adds one line per run to %USERPROFILE%\.macro-notes\fi-weekly.log (codes and
  counts only). It needs the pypdf package in the same Python (requirements.txt of this repository); without it
  nothing is fetched and the log says pypdf. To take the card down: set FI_WEEKLY_OFF to all first (the next run
  removes both reports), then delete data/fi_weekly.json and scripts/fi_weekly.py on main together.
#>
[CmdletBinding()]
param(
    [string]$RepoDir = "",
    [switch]$Yes,
    [switch]$Schedule,
    [switch]$Unschedule,
    [string]$At = "17:45",
    [string]$Late = "23:30",
    [string]$Morning = "07:30",
    [string]$TaskName = "MacroEveningSummary",
    [switch]$MorningDispatch,
    [switch]$ScheduleMorning,
    [switch]$UnscheduleMorning,
    [string]$MorningAt = "07:25",
    [string]$MorningTaskName = "MacroMorningDispatch"
)

$ErrorActionPreference = "Stop"
$NotesDir = Join-Path $env:USERPROFILE ".macro-notes"
$ErrorFile = Join-Path $NotesDir "evening-summary-error.txt"
$MorningErrorFile = Join-Path $NotesDir "morning-dispatch-error.txt"

function Resolve-Repo([string]$Dir) {
    if ([string]::IsNullOrWhiteSpace($Dir)) { throw "RepoDir is required" }
    $full = (Resolve-Path -LiteralPath $Dir).Path.TrimEnd("\")
    if (-not (Test-Path -LiteralPath (Join-Path $full "scripts\evening\evening_llm.py"))) {
        throw "RepoDir does not hold scripts\evening\evening_llm.py"
    }
    return $full
}

function Find-Python {
    # Python 3.13 by its install path - the default "python" on this PC is an older one
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
        (Join-Path $env:ProgramFiles "Python313\python.exe"),
        "C:\Python313\python.exe"
    )
    foreach ($p in $candidates) {
        if (Test-Path -LiteralPath $p) { return $p }
    }
    throw "Python 3.13 not found"
}

if ($Unschedule) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "removed task $TaskName"
        Write-Output "note: this also stopped the Fed people remark publisher (scripts\people_push.py), takedowns included:"
        Write-Output "  a remark marked N in the private log now stays on people.html."
        Write-Output "  to stop only the evening edition: switch EVENING_ENABLED off and register the task again with -Schedule."
        Write-Output "  to stop both: delete data/people_remarks.json and scripts/people_push.py on main."
    } else {
        Write-Output "no task named $TaskName"
    }
    exit 0
}

if ($Schedule) {
    $repo = Resolve-Repo $RepoDir
    $self = Join-Path $repo "scripts\evening\Evening-Summary.ps1"
    if (-not (Test-Path -LiteralPath $self)) { throw "Evening-Summary.ps1 not found inside RepoDir" }
    [void](Find-Python)
    $culture = [System.Globalization.CultureInfo]::InvariantCulture
    $when = [datetime]::ParseExact($At, "HH:mm", $culture)
    $whenLate = [datetime]::ParseExact($Late, "HH:mm", $culture)
    $whenMorning = [datetime]::ParseExact($Morning, "HH:mm", $culture)
    # hidden PowerShell, not a console window: closing a visible window would kill the run half way
    $arg = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Yes -RepoDir "{1}"' -f $self, $repo
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arg
    # the evening run, a late run and a run the morning after (Tue-Sat = the mornings after Mon-Fri)
    $triggers = @(
        (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $when),
        (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $whenLate),
        (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday,Wednesday,Thursday,Friday,Saturday -At $whenMorning)
    )
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 40) -MultipleInstances IgnoreNew
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
    Write-Output ("registered task {0}: Mon-Fri {1} and {2}, Tue-Sat {3}, folder {4}" -f $TaskName, $At, $Late, $Morning, $repo)
    exit 0
}

if ($UnscheduleMorning) {
    # only the morning task - the evening task (and the people and valuation-house steps in it) keeps running
    if (Get-ScheduledTask -TaskName $MorningTaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $MorningTaskName -Confirm:$false
        Write-Output "removed task $MorningTaskName (the evening task $TaskName is untouched)"
        Write-Output "note: GitHub's own morning schedule keeps running, only later; its delay mail may come again."
    } else {
        Write-Output "no task named $MorningTaskName"
    }
    exit 0
}

if ($ScheduleMorning) {
    $repo = Resolve-Repo $RepoDir
    $self = Join-Path $repo "scripts\evening\Evening-Summary.ps1"
    if (-not (Test-Path -LiteralPath $self)) { throw "Evening-Summary.ps1 not found inside RepoDir" }
    if (-not (Test-Path -LiteralPath (Join-Path $repo "scripts\morning_dispatch.py"))) { throw "RepoDir does not hold scripts\morning_dispatch.py" }
    [void](Find-Python)
    $culture = [System.Globalization.CultureInfo]::InvariantCulture
    $whenDispatch = [datetime]::ParseExact($MorningAt, "HH:mm", $culture)
    $argMorning = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -MorningDispatch -RepoDir "{1}"' -f $self, $repo
    $actionMorning = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argMorning
    # Tue-Sat = the mornings after the US business days Mon-Fri (the GitHub schedule is UTC Mon-Fri 22:17 = 07:17 here)
    $triggerMorning = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday,Wednesday,Thursday,Friday,Saturday -At $whenDispatch
    $settingsMorning = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principalMorning = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $MorningTaskName -Action $actionMorning -Trigger $triggerMorning -Settings $settingsMorning -Principal $principalMorning -Force | Out-Null
    Write-Output ("registered task {0}: Tue-Sat {1}, folder {2} (the evening task {3} is untouched)" -f $MorningTaskName, $MorningAt, $repo, $TaskName)
    exit 0
}

if ($MorningDispatch) {
    # The morning edition: start daily.yml (source=pc) when the edition of this slot is not on main yet.
    # morning_dispatch.py writes its own one line to morning-dispatch.log; this script only passes its exit code on
    # and leaves a short note in morning-dispatch-error.txt when it was not 0 (removed again on success).
    $mcode = 1
    try {
        $repo = Resolve-Repo $RepoDir
        $py = Find-Python
        $md = Join-Path $repo "scripts\morning_dispatch.py"
        if (-not (Test-Path -LiteralPath $md)) { throw "RepoDir does not hold scripts\morning_dispatch.py" }
        New-Item -ItemType Directory -Force -Path $NotesDir | Out-Null
        # Python 3.13 first on PATH, then the usual homes of gh and git
        $extraMorning = @(
            (Split-Path -Parent $py),
            (Join-Path $env:ProgramFiles "GitHub CLI"),
            (Join-Path $env:ProgramFiles "Git\cmd")
        ) | Where-Object { Test-Path -LiteralPath $_ }
        $env:PATH = (@($extraMorning) + @($env:PATH)) -join ";"
        $mdArgs = @("-X", "utf8", ('"{0}"' -f $md), "--repo-dir", ('"{0}"' -f $repo))
        $m = Start-Process -FilePath $py -ArgumentList $mdArgs -WindowStyle Hidden -Wait -PassThru
        $mcode = $m.ExitCode
    } catch {
        $mcode = 1
    }
    if ($mcode -eq 0) {
        Remove-Item -LiteralPath $MorningErrorFile -Force -ErrorAction SilentlyContinue
    } else {
        $stamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
        $morningLines = @(
            "morning dispatch: the morning run was not started by this PC",
            "at=$stamp exit=$mcode",
            "GitHub's own schedule still runs the morning edition, only later. Read the last line of morning-dispatch.log in this folder:",
            "  code=have        (not an error) the edition of this slot is already on main; nothing was started",
            "  code=dispatched  (not an error) daily.yml was started with source=pc; run= is its number (? = not found yet)",
            "  code=gh          gh failed or was not found (login, network, rights): gh auth status, then run -MorningDispatch once",
            "  code=shape       main's data/status.json or the run list was not the expected JSON; nothing was started",
            "  code=error       unexpected failure; kind= names it",
            "  no new line      the script did not start (Python, RepoDir or scripts\morning_dispatch.py missing in the folder)"
        )
        try {
            New-Item -ItemType Directory -Force -Path $NotesDir | Out-Null
            Set-Content -LiteralPath $MorningErrorFile -Value $morningLines -Encoding ASCII
        } catch {
        }
    }
    exit $mcode
}

if (-not $Yes) {
    Write-Output "usage: Evening-Summary.ps1 -Yes -RepoDir <folder>  |  -Schedule -RepoDir <folder> [-At HH:mm]  |  -Unschedule"
    Write-Output "       morning: -MorningDispatch -RepoDir <folder>  |  -ScheduleMorning -RepoDir <folder> [-MorningAt HH:mm]  |  -UnscheduleMorning"
    exit 64
}

$code = 1
$ready = $false
try {
    $repo = Resolve-Repo $RepoDir
    $py = Find-Python
    New-Item -ItemType Directory -Force -Path $NotesDir | Out-Null
    # Python 3.13 first on PATH (the pre-push hook calls "python"), then the usual homes of claude, gh and git
    $extra = @(
        (Split-Path -Parent $py),
        (Join-Path $env:USERPROFILE ".local\bin"),
        (Join-Path $env:ProgramFiles "GitHub CLI"),
        (Join-Path $env:ProgramFiles "Git\cmd")
    ) | Where-Object { Test-Path -LiteralPath $_ }
    $env:PATH = (@($extra) + @($env:PATH)) -join ";"
    $ready = $true
} catch {
    $code = 1
}

# Foreign net futures flows (KRX 3y/10y) - a separate step with its own try/catch, FIRST of all: KRX refuses the GitHub
# runners (403), so this PC fetches the two series and publishes data/foreign_flows.json only (2026-12-04). The other
# publishers' syncs do not know that file, while its own sync undoes the leftovers of all four, and it restores its file
# whenever it stops. It asks KRX only when a new trading day is due. It never touches $code or the error file and is
# skipped quietly while the folder does not hold the script yet. Its result goes to foreign-push.log only.
try {
    if ($ready) {
        $fx = Join-Path $repo "scripts\foreign_push.py"
        if (Test-Path -LiteralPath $fx) {
            $fxArgs = @("-X", "utf8", ('"{0}"' -f $fx), "--repo-dir", ('"{0}"' -f $repo))
            $x = Start-Process -FilePath $py -ArgumentList $fxArgs -WindowStyle Hidden -PassThru
            if (-not $x.WaitForExit(900000)) {
                # 15 minutes: stop it and put its file back, so the next steps do not find the folder dirty
                Stop-Process -Id $x.Id -Force -ErrorAction SilentlyContinue
                $t = Start-Process -FilePath $py -ArgumentList ($fxArgs + @("--tidy")) -WindowStyle Hidden -PassThru
                if (-not $t.WaitForExit(120000)) { Stop-Process -Id $t.Id -Force -ErrorAction SilentlyContinue }
            }
        }
    }
} catch {
}

# Valuation-house weekly reports - a separate step with its own try/catch, right after the foreign flows step: the other two publishers' syncs do
# not know data/fi_weekly.json, while its own sync undoes the leftovers of all three. It never touches $code or the
# error file and is skipped quietly while the folder does not hold the script yet. Its result goes to fi-weekly.log only.
try {
    if ($ready) {
        $fi = Join-Path $repo "scripts\fi_weekly.py"
        if (Test-Path -LiteralPath $fi) {
            $fiArgs = @("-X", "utf8", ('"{0}"' -f $fi), "--repo-dir", ('"{0}"' -f $repo))
            $w = Start-Process -FilePath $py -ArgumentList $fiArgs -WindowStyle Hidden -PassThru
            if (-not $w.WaitForExit(900000)) {
                # 15 minutes: stop it and put its file back, so the next two steps do not find the folder dirty
                Stop-Process -Id $w.Id -Force -ErrorAction SilentlyContinue
                $t = Start-Process -FilePath $py -ArgumentList ($fiArgs + @("--tidy")) -WindowStyle Hidden -PassThru
                if (-not $t.WaitForExit(120000)) { Stop-Process -Id $t.Id -Force -ErrorAction SilentlyContinue }
            }
        }
    }
} catch {
}

# Fed people remarks - a separate step with its own try/catch, BEFORE the evening step: its sync undoes the
# leftovers of an interrupted earlier run (its own file and the evening one) and it restores its file whenever it
# stops, so the evening publish below never finds the folder dirty because of it. It never touches $code or the
# error file, it runs even when the evening switch is off (people_push.py does its own sync to origin/main), and it
# is skipped quietly while the folder does not hold the script yet. Its result goes to people-push.log only.
try {
    if ($ready) {
        $people = Join-Path $repo "scripts\people_push.py"
        if (Test-Path -LiteralPath $people) {
            $source = Join-Path $NotesDir "people-remarks.json"
            $peopleArgs = @("-X", "utf8", ('"{0}"' -f $people), "--repo-dir", ('"{0}"' -f $repo), "--source", ('"{0}"' -f $source))
            $q = Start-Process -FilePath $py -ArgumentList $peopleArgs -WindowStyle Hidden -Wait -PassThru
            [void]$q.ExitCode
        }
    }
} catch {
}

# The evening summary - its exit code is the exit code of this script
try {
    if (-not $ready) { throw "setup failed" }
    $script = Join-Path $repo "scripts\evening\evening_llm.py"
    $argList = @("-X", "utf8", ('"{0}"' -f $script), "run", "--repo-dir", ('"{0}"' -f $repo), "--dispatch")
    $p = Start-Process -FilePath $py -ArgumentList $argList -WindowStyle Hidden -Wait -PassThru
    $code = $p.ExitCode
} catch {
    $code = 1
}

if ($code -eq 0) {
    Remove-Item -LiteralPath $ErrorFile -Force -ErrorAction SilentlyContinue
} else {
    $stamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
    $lines = @(
        "evening summary: nothing was published by this run",
        "at=$stamp exit=$code",
        "exit 2 = the summary layer was not published; the rules edition is untouched. exit 1 = unexpected failure.",
        "Read the last lines of evening-summary.log in this folder and look for code=... and why=...",
        "  code=exit, result or timeout: the why= word right after it says which kind of failure it was",
        "    why=auth     the claude login was refused: open a terminal, start claude once and run /login",
        "    why=limit    the plan usage limit was reached: run /usage in claude for the reset time; the 23:30 and 07:30 runs try again",
        "    why=billing  billing or credits: check the plan, the usage credits and the account status",
        "    why=model    the model was not found: check the --model value (default claude-opus-5-5) and the plan's model access",
        "    why=server   the API was overloaded or failed; the next scheduled run tries again",
        "    why=start    claude stopped before its first event (no login found, or a new CLI version rejects a flag): start claude once in a terminal (it asks for a login if needed); if it works, check claude --version and ARGS in evening_llm.py",
        "    why=other or no why   open a terminal and start claude once; if it works, look at the cli=, effort= and model= words of the line",
        "  code=missing                 the claude CLI was not found (PATH or the default install folder)",
        "  code=stream                  claude wrote output that is not the expected event stream (too large or not JSON); nothing was used",
        "  code=tools or code=tool_use  the claude CLI did not start isolated (a tool, MCP, skill, plugin or hook); nothing was sent or the answer was dropped; right after a CLI update, suspect a hook event of a built-in plugin first",
        "  code=context                 more than the question reached the model (CLAUDE.md, rules, a plugin) or the input count looks broken; no post was sent",
        "  code=account                 MRC_CLAUDE_API_KEY is set but claude did not run on that API key (key= is not api); no post was sent: the variable did reach claude, so check that this CLI version still uses ANTHROPIC_API_KEY in -p (claude --version, authentication precedence) and that no managed setting forces a login method; or delete the variable to go back to the plan login",
        "  remap=1 (not an error)       another model than the requested one answered; the summary was still used, model= names it",
        "  code=switch                  the EVENING_ENABLED variable could not be read (gh login, network); nothing was started",
        "  code=unread                  no post could be fetched from the channel previews",
        "  code=blind                   .blind_patterns is missing in the publish folder, or a sentence matched it",
        "  code=dirty, scope or head    the publish folder holds other changes or is not at origin/main; use it for nothing else",
        "  code=moved                   the edition changed or was withdrawn while the sentences were made; the next run redoes it",
        "  code=push                    the push was refused (gh login, network, or the pre-push check)"
    )
    try {
        New-Item -ItemType Directory -Force -Path $NotesDir | Out-Null
        Set-Content -LiteralPath $ErrorFile -Value $lines -Encoding ASCII
    } catch {
    }
}

exit $code
