/*
 * Copyright (C) 2026 CosmicIndustries
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#pragma once

#include <cppunit/TestFixture.h>
#include <cppunit/extensions/HelperMacros.h>

class SceneryRangeTests : public CppUnit::TestFixture
{
    CPPUNIT_TEST_SUITE(SceneryRangeTests);
    CPPUNIT_TEST(testLegacyRangeAtLowAltitude);
    CPPUNIT_TEST(testHorizonBlendNeverReducesLegacyRange);
    CPPUNIT_TEST(testHorizonAtOneHundredThousandFeet);
    CPPUNIT_TEST(testConfiguredRangeCap);
    CPPUNIT_TEST(testAltitudeAdjustedAtmosphericVisibility);
    CPPUNIT_TEST(testGeometricHorizonLimitsVisibility);
    CPPUNIT_TEST(testDisabledExtension);
    CPPUNIT_TEST(testInvalidInputsAreBounded);
    CPPUNIT_TEST_SUITE_END();

public:
    void testLegacyRangeAtLowAltitude();
    void testHorizonBlendNeverReducesLegacyRange();
    void testHorizonAtOneHundredThousandFeet();
    void testConfiguredRangeCap();
    void testAltitudeAdjustedAtmosphericVisibility();
    void testGeometricHorizonLimitsVisibility();
    void testDisabledExtension();
    void testInvalidInputsAreBounded();
};
