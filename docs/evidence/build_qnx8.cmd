@echo off
rem Cross-build the ServoRT daemon for QNX SDP 8.0 with qcc, for x86_64 and aarch64le.
rem Run from the repository root:   docs\evidence\build_qnx8.cmd [SDP folder]
rem Default SDP folder: %USERPROFILE%\qnx800 (install it with QNX Software Center).
rem Output: native\build\qnx8-<arch>\qnx_rt_daemon and one build log per arch in docs\evidence.
setlocal enableextensions
set "SDP=%~1"
if "%SDP%"=="" set "SDP=%USERPROFILE%\qnx800"
if not exist "%SDP%\qnxsdp-env.bat" (
  echo QNX SDP not found: "%SDP%\qnxsdp-env.bat" does not exist.
  exit /b 2
)
call "%SDP%\qnxsdp-env.bat" >nul
set "LOGS=%CD%\docs\evidence"
set "SRC=core\pid_controller.cpp core\safety_watchdog.cpp core\plant_model.cpp platform\qnx8\qnx_rt_daemon.cpp"

pushd native
set RC_X86=1
set RC_ARM=1

if not exist build\qnx8-x86_64 mkdir build\qnx8-x86_64
qcc -Vgcc_ntox86_64_cxx -std=gnu++17 -O2 -Wall -Wextra -Wpedantic -Icore %SRC% -lslog2 -o build\qnx8-x86_64\qnx_rt_daemon > "%LOGS%\build-x86_64.log" 2>&1
set RC_X86=%errorlevel%
qcc -Vgcc_ntox86_64_cxx -std=gnu++17 -O2 -Wall -Wextra -Wpedantic platform\qnx8\servort_ctl.cpp -o build\qnx8-x86_64\servort_ctl >> "%LOGS%\build-x86_64.log" 2>&1
if errorlevel 1 set RC_X86=1
if %RC_X86%==0 ntox86_64-readelf -h build\qnx8-x86_64\qnx_rt_daemon >> "%LOGS%\build-x86_64.log" 2>&1

if not exist build\qnx8-aarch64le mkdir build\qnx8-aarch64le
qcc -Vgcc_ntoaarch64le_cxx -std=gnu++17 -O2 -Wall -Wextra -Wpedantic -Icore %SRC% -lslog2 -o build\qnx8-aarch64le\qnx_rt_daemon > "%LOGS%\build-aarch64le.log" 2>&1
set RC_ARM=%errorlevel%
qcc -Vgcc_ntoaarch64le_cxx -std=gnu++17 -O2 -Wall -Wextra -Wpedantic platform\qnx8\servort_ctl.cpp -o build\qnx8-aarch64le\servort_ctl >> "%LOGS%\build-aarch64le.log" 2>&1
if errorlevel 1 set RC_ARM=1
if %RC_ARM%==0 ntoaarch64-readelf -h build\qnx8-aarch64le\qnx_rt_daemon >> "%LOGS%\build-aarch64le.log" 2>&1
popd

echo x86_64   : %RC_X86%  (0 = built)
echo aarch64le: %RC_ARM%  (0 = built)
set /a RC=%RC_X86%+%RC_ARM%
endlocal & exit /b %RC%
