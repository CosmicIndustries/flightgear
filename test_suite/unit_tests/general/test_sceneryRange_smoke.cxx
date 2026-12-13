/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Standalone smoke test for the high-altitude scenery range helper.
 */

#include <cassert>
#include <cmath>
#include <limits>

#include <Scenery/sceneryRange.hxx>

int main()
{
    using flightgear::highAltitudeSceneryRangeM;
    using flightgear::SceneryEarthMeanRadiusM;

    assert(std::abs(highAltitudeSceneryRangeM(
        100.0, 100000.0, 80000.0, 650000.0) - 80000.0) < 0.01);

    constexpr double altitude100kFtM = 30480.0;
    const double horizonM = SceneryEarthMeanRadiusM * std::acos(
        SceneryEarthMeanRadiusM / (SceneryEarthMeanRadiusM + altitude100kFtM));
    assert(std::abs(highAltitudeSceneryRangeM(
        altitude100kFtM, 650000.0, 80000.0, 650000.0) - horizonM) < 0.01);

    assert(std::abs(highAltitudeSceneryRangeM(
        altitude100kFtM, 650000.0, 80000.0, 250000.0) - 250000.0) < 0.01);
    const double altitudeAdjustedVisibilityM = highAltitudeSceneryRangeM(
        altitude100kFtM, 120000.0, 80000.0, 650000.0);
    assert(altitudeAdjustedVisibilityM > 350000.0);
    assert(altitudeAdjustedVisibilityM < 390000.0);
    assert(std::abs(highAltitudeSceneryRangeM(
        altitude100kFtM, 50000.0, 80000.0, 0.0) - 50000.0) < 0.01);
    assert(std::abs(highAltitudeSceneryRangeM(
        std::numeric_limits<double>::quiet_NaN(),
        50000.0, 80000.0, 650000.0) - 50000.0) < 0.01);

    return 0;
}
