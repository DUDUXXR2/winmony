"""Report observed startup evidence from existing console logs without treating config names as running processes."""
from __future__ import annotations
import json,re,sys
from pathlib import Path

def analyze(raw: str) -> dict:
    clean=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',raw)
    mounts=sorted(set(re.findall(r'(?m)^WINMONY_MOUNT_OK=([a-z_]+)\s*$',clean)))
    running=[]
    for line in clean.splitlines():
        m=re.match(r'^\s*(\d+)\s+\S+\s+\d+:\d+\s+(.*)$',line)
        if not m:continue
        command=m.group(2)
        if command.startswith('grep '):continue
        name=re.search(r'(?:/system/bin/|\{)(hilogd|samgr|appspawn)(?:\s|\}|$)',command)
        if name:running.append(name.group(1))
    started=sorted(set(re.findall(r'ServiceStart started info ([A-Za-z0-9_.-]+)\(pid ',clean)))
    jobs=sorted(set(re.findall(r'boot job ([A-Za-z0-9_.-]+) start',clean)))
    accepted=[int(x) for x in re.findall(r'WINMONY_SPM_BOOTSTRAP accepted=(\d+)',clean)]
    # Never confuse the synthetic protocol self-test with firmware-generated frames.
    actual=clean.partition('WINMONY_ACTUAL_DISPLAY_LOG')[2].partition('WINMONY_APP_SPAWN_STATE')[0]
    if 'WINMONY_ACTUAL_DISPLAY_FINAL' in clean:
        actual=clean.partition('WINMONY_ACTUAL_DISPLAY_FINAL')[2].partition('WINMONY_SERVICE_PROBE_DONE')[0]
    screen_services=[name for name in ('render_service','foundation','sceneboard') if name in started]
    return {'display_synthetic_selftest': 'WINMONY_DISPLAY_PROTOCOL_SELFTEST_OK' in clean, 'display_actual_listen': 'WINMONY_DISPLAY_BRIDGE_LISTEN' in actual, 'display_actual_handshake': 'WINMONY_DMSG_HELLO' in actual, 'display_actual_frame_count': actual.count('WINMONY_DISPLAY_FRAME_PRESENTED'), 'desktop_service_start_events': screen_services, 'samgr_ready_failed': 'SAMGR: set samgr ready ret : failed' in clean, 'read_only_partitions':mounts,'original_init_observed':bool(re.search(r'(?m)^INIT_PID=\d+',clean)), 'service_processes_observed':sorted(set(running)), 'service_start_events':started, 'boot_jobs_observed':jobs, 'spm_records_accepted_min':max(accepted,default=0), 'virtual_fstab_missing_errors':clean.count('Open /vendor/etc/fstab.msh failed'), 'spm_interface_errors':len(re.findall(r'TrySpmAddEntries:\d+\]Failed to add native SPM entry to kernel',clean)), 'watchdog_open_errors':len(re.findall(r"Can't open /dev/watchdog",clean)), 'hilog_connection_errors':clean.count("HiLogBase: Can't connect to server"), 'probe_completed':'WINMONY_SERVICE_PROBE_DONE' in clean and bool(re.search(r'(?m)^WINMONY_RC=0\s*$',clean)), 'desktop_verified':False}

if __name__=='__main__':
    p=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'.local-state'/'pc-services-fast-console.log'
    report=analyze(p.read_text(encoding='utf-8',errors='replace'));print(json.dumps(report,ensure_ascii=False,indent=2))
