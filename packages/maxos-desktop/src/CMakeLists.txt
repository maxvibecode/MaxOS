cmake_minimum_required(VERSION 3.25)
project(maxos-desktop LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)
set(CMAKE_INCLUDE_CURRENT_DIR ON)
include(GNUInstallDirs)
add_compile_options(-Wall -Wextra -Wno-missing-field-initializers)

find_package(Qt6 6.8 REQUIRED COMPONENTS Core Gui Qml Quick DBus Svg Network WaylandClient Widgets Concurrent)
find_package(LayerShellQt REQUIRED)
find_package(KF6PulseAudioQt REQUIRED)
find_package(KF6NetworkManagerQt REQUIRED)
find_package(KF6BluezQt REQUIRED)
find_package(PolkitQt6-1 REQUIRED)
qt_standard_project_setup(REQUIRES 6.8)
qt_policy(SET QTP0004 NEW)

# One program holds the shell and all MaxOS apps. It decides by the name it was
# started with, so every app shares the same code in memory.
qt_add_executable(maxos-desktop core/main.cpp)

file(GLOB CORE_SOURCES CONFIGURE_DEPENDS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR} core/*.cpp core/*.h)
list(REMOVE_ITEM CORE_SOURCES core/main.cpp)
file(GLOB QML_SOURCES CONFIGURE_DEPENDS RELATIVE ${CMAKE_CURRENT_SOURCE_DIR}
	ui/*.qml shell/*.qml apps/*.qml apps/*/*.qml)
foreach(file ${QML_SOURCES})
	get_filename_component(type ${file} NAME)
	set_source_files_properties(${file} PROPERTIES QT_RESOURCE_ALIAS ${type})
	file(STRINGS ${file} singleton REGEX "^pragma Singleton")
	if(singleton)
		set_source_files_properties(${file} PROPERTIES QT_QML_SINGLETON_TYPE TRUE)
	endif()
endforeach()
# Bytecode only: compiling the scripts to C++ as well makes the program larger, and
# it leaves out reads whose value is not used, such as the ones that make a binding
# follow Prefs.revision
set_target_properties(maxos-desktop PROPERTIES QT_QMLCACHEGEN_ARGUMENTS "--only-bytecode")
qt_add_qml_module(maxos-desktop
	URI MaxOS
	VERSION 1.0
	RESOURCE_PREFIX /qt/qml
	NO_PLUGIN
	SOURCES ${CORE_SOURCES}
	QML_FILES ${QML_SOURCES}
)

file(GLOB PROTOCOLS ${CMAKE_CURRENT_SOURCE_DIR}/protocols/*.xml)
qt_generate_wayland_protocol_client_sources(maxos-desktop FILES ${PROTOCOLS}
	${MAXOS_SHELL_PROTOCOL})

# English needs its plural forms as a translation: "1 minute", "2 minutes"
find_program(LUPDATE lupdate PATHS /usr/lib/qt6/bin REQUIRED)
find_program(LRELEASE lrelease PATHS /usr/lib/qt6/bin REQUIRED)
find_package(Python3 REQUIRED COMPONENTS Interpreter)
file(GLOB_RECURSE TEXTS CONFIGURE_DEPENDS core/*.cpp ui/*.qml shell/*.qml apps/*.qml)
add_custom_command(OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/en.qm
	COMMAND ${LUPDATE} -silent -pluralonly -no-obsolete -source-language en_US -target-language en_US core ui shell apps -ts ${CMAKE_CURRENT_BINARY_DIR}/en.ts
	COMMAND ${Python3_EXECUTABLE} plurals.py ${CMAKE_CURRENT_BINARY_DIR}/en.ts
	COMMAND ${LRELEASE} -silent ${CMAKE_CURRENT_BINARY_DIR}/en.ts -qm ${CMAKE_CURRENT_BINARY_DIR}/en.qm
	WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
	DEPENDS ${TEXTS} plurals.py)
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/en.qm PROPERTIES QT_RESOURCE_ALIAS en.qm)
qt_add_resources(maxos-desktop texts PREFIX /i18n BASE ${CMAKE_CURRENT_BINARY_DIR} FILES ${CMAKE_CURRENT_BINARY_DIR}/en.qm)

target_include_directories(maxos-desktop PRIVATE core)
target_link_libraries(maxos-desktop PRIVATE
	Qt6::Core Qt6::Gui Qt6::GuiPrivate Qt6::Qml Qt6::Quick Qt6::DBus Qt6::Svg Qt6::Network Qt6::Concurrent
	Qt6::WaylandClient Qt6::WaylandClientPrivate
	LayerShellQt::Interface KF6::PulseAudioQt KF6::NetworkManagerQt KF6::BluezQt
	PolkitQt6-1::Agent PolkitQt6-1::Core pam xkbcommon)
install(TARGETS maxos-desktop RUNTIME DESTINATION ${CMAKE_INSTALL_LIBEXECDIR}/maxos)
