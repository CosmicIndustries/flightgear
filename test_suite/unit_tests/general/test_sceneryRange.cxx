/*
 * Copyright (C) 2026 CosmicIndustries
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#include "test_sceneryRange.hxx"

#include <cmath>
#include <limits>

#include <Scenery/sceneryRange.hxx>

void SceneryRangeTests::testLegacyRangeAtLowAltitude()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(100.0, 100000.0, 80000.0, 650000.0);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(80000.0, range, 0.01);
}

void SceneryRangeTests::testHorizonBlendNeverReducesLegacyRange()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(1001.0, 650000.0, 300000.0, 650000.0);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(300000.0, range, 0.01);
}

void SceneryRangeTests::testHorizonAtOneHundredThousandFeet()
{
    constexpr double altitude100kFtM = 30480.0;
    const double range =
        flightgear::highAltitudeSceneryRangeM(altitude100kFtM, 650000.0, 80000.0, 650000.0);
    const double expectedHorizon = flightgear::SceneryEarthMeanRadiusM *
        std::acos(flightgear::SceneryEarthMeanRadiusM /
                  (flightgear::SceneryEarthMeanRadiusM + altitude100kFtM));

    CPPUNIT_ASSERT(range > 600000.0);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(expectedHorizon, range, 0.01);
}

void SceneryRangeTests::testConfiguredRangeCap()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(30480.0, 650000.0, 80000.0, 250000.0);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(250000.0, range, 0.01);
}

void SceneryRangeTests::testAltitudeAdjustedAtmosphericVisibility()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(30480.0, 80000.0, 80000.0, 650000.0);
    CPPUNIT_ASSERT(range > 250000.0);
    CPPUNIT_ASSERT(range < 290000.0);
}

void SceneryRangeTests::testGeometricHorizonLimitsVisibility()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(30480.0, 1000000.0, 80000.0, 650000.0);
    const double horizonArcM = flightgear::SceneryEarthMeanRadiusM *
        std::acos(flightgear::SceneryEarthMeanRadiusM /
                  (flightgear::SceneryEarthMeanRadiusM + 30480.0));
    CPPUNIT_ASSERT_DOUBLES_EQUAL(horizonArcM, range, 1.0);
}

void SceneryRangeTests::testDisabledExtension()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(30480.0, 50000.0, 80000.0, 0.0);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(50000.0, range, 0.01);
}

void SceneryRangeTests::testInvalidInputsAreBounded()
{
    const double range =
        flightgear::highAltitudeSceneryRangeM(
            std::numeric_limits<double>::quiet_NaN(), 50000.0, 80000.0, 650000.0);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(50000.0, range, 0.01);
}
