set(TESTSUITE_SOURCES
    ${TESTSUITE_SOURCES}
    ${CMAKE_CURRENT_SOURCE_DIR}/TestSuite.cxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test-mktime.cxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test_Views.cxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test_sceneryRange.cxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test_vpbLodRange.cxx
    PARENT_SCOPE
)

set(TESTSUITE_HEADERS
    ${TESTSUITE_HEADERS}
    ${CMAKE_CURRENT_SOURCE_DIR}/test-mktime.hxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test_Views.hxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test_sceneryRange.hxx
    ${CMAKE_CURRENT_SOURCE_DIR}/test_vpbLodRange.hxx
    PARENT_SCOPE
)
