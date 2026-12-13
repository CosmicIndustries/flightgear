// SPDX-FileName: FSDPStandaloneMain.cxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later

#include "test_fsdp.hxx"

#include <cppunit/extensions/TestFactoryRegistry.h>
#include <cppunit/ui/text/TestRunner.h>

CPPUNIT_TEST_SUITE_NAMED_REGISTRATION(FSDPTests, "FSDP");

int main()
{
    CppUnit::TextUi::TestRunner runner;
    runner.addTest(CppUnit::TestFactoryRegistry::getRegistry("FSDP").makeTest());
    return runner.run() ? 0 : 1;
}
