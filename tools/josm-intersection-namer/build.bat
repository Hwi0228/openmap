@echo off
setlocal
cd /d "%~dp0"
if not defined JOSM_JAR set "JOSM_JAR=lib-josm-tested.jar"
if not exist "%JOSM_JAR%" (
  echo JOSM API JAR not found: %JOSM_JAR%
  echo Download https://josm.openstreetmap.de/download/josm-tested.jar
  exit /b 1
)
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
mkdir build
mkdir dist
(for /r src %%F in (*.java) do @echo %%F) > sources.txt
javac --release 17 -encoding UTF-8 -cp "%JOSM_JAR%" -d build @sources.txt
if errorlevel 1 exit /b 1
> manifest.mf echo Manifest-Version: 1.0
>> manifest.mf echo Plugin-Class: org.openstreetmap.josm.plugins.intersectionnamer.IntersectionNamerPlugin
>> manifest.mf echo Plugin-Mainversion: 19700
>> manifest.mf echo Plugin-Version: 1.0.0
>> manifest.mf echo Plugin-Description: Automatically generate unique names for road intersections.
>> manifest.mf echo Plugin-Minimum-Java-Version: 17
>> manifest.mf echo Author: Hwi0228
>> manifest.mf echo.
jar cfm dist\IntersectionNamer.jar manifest.mf -C build .
if errorlevel 1 exit /b 1
echo Built dist\IntersectionNamer.jar
