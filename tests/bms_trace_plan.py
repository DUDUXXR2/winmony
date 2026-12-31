"""Read-only BMS diagnostics, enabled only with a temporary QEMU data overlay."""
BEFORE_INIT = r"""
t=/sys/kernel/tracing/instances/winmony
if [ ! -d /sys/kernel/tracing/instances ]; then mount -t tracefs nodev /sys/kernel/tracing 2>/dev/null || true; fi
if mkdir "$t" 2>/dev/null && [ -e "$t/events/signal/signal_generate/filter" ]; then
    if echo 64 > "$t/buffer_size_kb" && echo 'sig == 9 || sig == 15' > "$t/events/signal/signal_generate/filter" && echo 1 > "$t/events/signal/signal_generate/enable"; then
        echo WINMONY_SIGNAL_TRACE_ENABLED
    else echo WINMONY_SIGNAL_TRACE_UNAVAILABLE; fi
else echo WINMONY_SIGNAL_TRACE_UNAVAILABLE; fi
echo WINMONY_BEFORE_INIT_METADATA
for d in system vendor chip_prod sys_prod; do
    for f in $(grep -lE '((stop|restart|reset) +foundation|/system/bin/render_service)' "$d"/etc/init/*.cfg 2>/dev/null); do
        test -f "$f" || continue; echo "WINMONY_SERVICE_POLICY=$f"; grep -E '"name"|on-restart|onrestart|critical|restart |reset |stop |start |render_service|foundation|timeout' "$f" | cut -c1-240
    done
done
for p in /data/service/el1/public/profiles /data/service/el1/public/bms/bundle_manager_service; do
    ls -ldn "/tmp/hmroot$p" || true
    timeout 15 /mnt/msh-bms-trace /tmp/hmroot /system/bin/toybox toybox ls -ldn "$p" || true
done
"""
AFTER_INIT = r"""(
    umask 077
    for i in $(seq 1 120); do
        if pidof hilogd >/dev/null; then
            timeout 1500 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -e 'Rdb|RDB|Sqlite|SQLite|bmsdb|CreateTable|no such table|rebuild|BMSInstaller|render_service/|kill.*foundation' 2>&1 | head -c 4194304 > /tmp/bms-init.log
            grep -q "CODE: -44" /tmp/bms-init.log && break
            [ "$(wc -c </tmp/bms-init.log)" -gt 2048 ] && break
        fi
        sleep 1
    done
) </dev/null >/tmp/bms-monitor.log 2>&1 &"""

# Capture first account/storage errors before the small global hilog ring overwrites them.
# No key/token/password fields, files, payloads or external services are used.
ACCOUNT_MONITOR = r"""(
    umask 077
    for i in $(seq 1 48); do
        if pidof hilogd >/dev/null; then
            if test -e /tmp/account-init.log && test "$(wc -c </tmp/account-init.log)" -ge 1048576; then break; fi
            printf 'WINMONY_ACCOUNT_SAMPLE=%s\n' "$i" >>/tmp/account-init.log
            timeout 10 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -x 2>&1 |
                grep -iE 'accountmgr/|storage_daemon/StorageDaemon|storage_manager/StorageManager' |
                grep -iE 'init|create|activate|prepare|GetOsAccountType|tee|kvstore|fscrypt|keymanager|userId|accounttype|4194355|4194349|4194336|fail|error' |
                grep -viE 'OpenUuidFile|unknown log|password|passcode|token|secret|credential|key value|key material' |
                head -c 65536 >>/tmp/account-init.log
            printf '\n' >>/tmp/account-init.log
        fi
        sleep 8
    done
) </dev/null >/tmp/account-monitor.log 2>&1 &"""

# The actual BMS OnCreateNewUser reported SceneBoard absence, so preserve
# original installer messages for those exact system bundles before ring turnover.
SCENE_MONITOR = r"""(
    umask 077
    for i in $(seq 1 120); do
        if pidof hilogd >/dev/null; then
            timeout 7200 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -e 'SceneBoard|sceneboard|SettingsData|settingsdata|ProcessBundleInstallStatus|CheckCriticalAppAreInstalled' 2>/tmp/scene-install-error.log |
                head -c 2097152 > /tmp/scene-install.log
            [ -s /tmp/scene-install.log ] && break
        fi
        sleep 1
    done
) </dev/null >/tmp/scene-install-monitor.log 2>&1 &"""

# Generic original installer stage messages are correlated by timestamp/TID
# with the separate exact SceneBoard query. Keep both regexes short.
SCENE_NATIVE_MONITOR = r"""(
    umask 077
    for i in $(seq 1 120); do
        if pidof hilogd >/dev/null; then
            timeout 7200 /mnt/msh-spm-bootstrap /tmp/hmroot /system/bin/hilog hilog -e 'CreateBundleAndDataDir|ExtractModule|CheckSoEncryption|CODE_CRYPTO|checkSoEncryptedFunc' 2>/tmp/scene-native-error.log |
                head -c 2097152 > /tmp/scene-native.log
            [ -s /tmp/scene-native.log ] && break
        fi
        sleep 1
    done
) </dev/null >/tmp/scene-native-monitor.log 2>&1 &"""

READ_ONLY_ACTIONS = {
    "scene_native_trace": """if test -r /tmp/scene-native.log; then echo WINMONY_ORIGINAL_NATIVE_INSTALL; grep -iE 'foundation/BMS|foundation/Bundle|CODE_CRYPTO' /tmp/scene-native.log | grep -viE 'password|passcode|token|secret|credential|key value|key material' | head -n 25 | cut -c1-340; echo WINMONY_ORIGINAL_NATIVE_RECENT; grep -iE 'foundation/BMS|foundation/Bundle|CODE_CRYPTO' /tmp/scene-native.log | grep -viE 'password|passcode|token|secret|credential|key value|key material' | tail -n 60 | cut -c1-340; else echo WINMONY_NATIVE_CAPTURE_UNAVAILABLE; fi; if test -s /tmp/scene-native-error.log; then echo WINMONY_NATIVE_MONITOR_STATUS; grep -iE 'invalid|regex|length|argument|failed|error' /tmp/scene-native-error.log | grep -viE 'password|passcode|token|secret|credential|key value|key material' | head -n 8 | cut -c1-200; fi; true""",
    "scene_install_trace": """if test -r /tmp/scene-install.log; then echo WINMONY_ORIGINAL_SCENE_INSTALL; grep -iE 'foundation/BMS|foundation/Bundle|CODE_CRYPTO' /tmp/scene-install.log | grep -viE 'password|passcode|token|secret|credential|key value|key material' | head -n 50 | cut -c1-340; echo WINMONY_ORIGINAL_SCENE_RECENT; grep -iE 'foundation/BMS|foundation/Bundle|CODE_CRYPTO' /tmp/scene-install.log | grep -viE 'password|passcode|token|secret|credential|key value|key material' | tail -n 80 | cut -c1-340; else echo WINMONY_SCENE_CAPTURE_UNAVAILABLE; fi; if test -s /tmp/scene-install-error.log; then echo WINMONY_SCENE_MONITOR_STATUS; grep -iE 'invalid|regex|length|argument|failed|error' /tmp/scene-install-error.log | grep -viE 'password|passcode|token|secret|credential|key value|key material' | head -n 8 | cut -c1-200; fi; true""",
    "account_init_early": """if test -r /tmp/account-init.log; then echo WINMONY_ACCOUNT_FIRST_SAMPLES; grep -iE 'accountmgr/|storage_daemon/|storage_manager/' /tmp/account-init.log | head -n 130 | cut -c1-320; else echo WINMONY_ACCOUNT_CAPTURE_UNAVAILABLE; fi""",
    "account_init_type": """if test -r /tmp/account-init.log; then grep -iE 'GetOsAccountType|TEE|accountType|4194355|Create.*Account|Init.*Account|PrepareUser|ActivateUser' /tmp/account-init.log | awk '!seen[$0]++' | head -n 100 | cut -c1-320; else echo WINMONY_ACCOUNT_CAPTURE_UNAVAILABLE; fi""",
    "account_init_latest": """if test -r /tmp/account-init.log; then grep -iE 'accountmgr/|storage_daemon/|storage_manager/' /tmp/account-init.log | tail -n 90 | cut -c1-320; else echo WINMONY_ACCOUNT_CAPTURE_UNAVAILABLE; fi""",
    "service_policy": """for f in /tmp/hmroot/system/etc/init/*foundation*.cfg /tmp/hmroot/system/etc/init/*render_service*.cfg; do test -f "$f" || continue; echo "$f"; grep -iE 'onrestart|restart |critical|timeout|start |stop |foundation|render_service' "$f" | head -n 45; done""",
    "foundation_exit": r"""tr '<' '\n' < /tmp/run/kmsg | grep -Ei 'foundation|render_service' | grep -Ei 'exit|died|signal|timeout|restart|kill|watchdog|crash' | tail -n 60 | cut -c1-300""",
    "service_signals": """grep '^WMSIG ' /tmp/run/rt.log | tail -n 50; if test -r /sys/kernel/tracing/instances/winmony/trace; then grep -E 'foundation|render_service|sa_main' /sys/kernel/tracing/instances/winmony/trace | tail -n 50; else echo WINMONY_SIGNAL_TRACE_UNAVAILABLE; fi""",
    "bms_install_calls": """echo WINMONY_BMS_INSTALL_PATH_METADATA; grep '^WMBMSPATH ' /tmp/run/rt.log | tail -n 140; true""",
    "account_db_calls": """echo WINMONY_ACCOUNT_DB_METADATA_ONLY; grep '^WMACCOUNTDB ' /tmp/run/rt.log | tail -n 120; true""",
    "bms_recent_calls": """grep '^WMFS ' /tmp/run/rt.log | tail -n 100""",
    "bms_first_errors": """if test -r /tmp/bms-init.log; then grep -iE 'foundation/|bmsdb' /tmp/bms-init.log | grep -iE ' [EWF] |fail|error|rebuild|createTable' | head -n 110; else echo WINMONY_BMS_EARLY_LOG_UNAVAILABLE; fi""",
    "bms_progress": """if test -r /tmp/bms-init.log; then grep -iE 'foundation/|bmsdb' /tmp/bms-init.log | tail -n 60; else echo WINMONY_BMS_EARLY_LOG_UNAVAILABLE; fi""",
}

def trace_bms_plan(lines,scene_monitor=False):
    result=list(lines)
    matches=[i for i,line in enumerate(result) if line.startswith("env PATH=/system/bin:/bin:/sbin /mnt/msh-spm-bootstrap 1/tmp/hmroot")]
    if len(matches)!=1:raise RuntimeError("Expected a single original init command")
    i=matches[0]
    if result[i+1]!="echo INIT_PID=$!":raise RuntimeError("Unexpected init sequence")
    result[i]=result[i].replace("/mnt/msh-spm-bootstrap 1/tmp/hmroot","/mnt/msh-bms-trace 1/tmp/hmroot")
    result.insert(i,BEFORE_INIT)
    result.insert(i+3,AFTER_INIT)
    result.insert(i+4,ACCOUNT_MONITOR)
    if scene_monitor:
        result.insert(i+5,SCENE_MONITOR)
        result.insert(i+6,SCENE_NATIVE_MONITOR)
    return result
