@echo off
setlocal
if not exist "lib\josm-tested.jar" (
  echo ERROR: Put josm-tested.jar in lib\
  exit /b 1
)
if exist build rmdir /s /q build
if not exist build mkdir build
if not exist dist mkdir dist
dir /s /b src\*.java > sources.txt
javac --release 17 -encoding UTF-8 -cp "lib\josm-tested.jar" -d build @sources.txt
if errorlevel 1 exit /b 1
(
  echo Manifest-Version: 1.0
  echo Plugin-Class: org.openstreetmap.josm.plugins.residentialareagenerator.ResidentialAreaGeneratorPlugin
  echo Plugin-Mainversion: 19700
  echo Plugin-Version: 1.0.0
  echo Plugin-Description: Generate draft residential area layouts from a selected closed way.
  echo Plugin-Minimum-Java-Version: 17
  echo Author: Hwi0228
  echo.
) > manifest.mf
jar cfm dist\ResidentialAreaGenerator.jar manifest.mf -C build .
if errorlevel 1 exit /b 1
echo Built dist\ResidentialAreaGenerator.jar
