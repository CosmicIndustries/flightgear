/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#pragma once

#include <cppunit/TestFixture.h>
#include <cppunit/extensions/HelperMacros.h>

class VPBLodRangeTests : public CppUnit::TestFixture
{
    CPPUNIT_TEST_SUITE(VPBLodRangeTests);
    CPPUNIT_TEST(testExtendsOnlyLargeDistancePagedLODs);
    CPPUNIT_TEST(testDoesNotShortenAnExistingFarRange);
    CPPUNIT_TEST(testRestoresAuthoredRangesWhenDescending);
    CPPUNIT_TEST(testRejectsInvalidInputs);
    CPPUNIT_TEST_SUITE_END();

public:
    void testExtendsOnlyLargeDistancePagedLODs();
    void testDoesNotShortenAnExistingFarRange();
    void testRestoresAuthoredRangesWhenDescending();
    void testRejectsInvalidInputs();
};
