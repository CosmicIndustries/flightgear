// SPDX-FileName: test_fsdp.hxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <cppunit/TestFixture.h>
#include <cppunit/extensions/HelperMacros.h>

class FSDPTests : public CppUnit::TestFixture
{
    CPPUNIT_TEST_SUITE(FSDPTests);
    CPPUNIT_TEST(testRoundTrip);
    CPPUNIT_TEST(testGoldenWireVector);
    CPPUNIT_TEST(testDeterministicRoundTripSweep);
    CPPUNIT_TEST(testRejectsMalformedPackets);
    CPPUNIT_TEST(testSequenceWraparound);
    CPPUNIT_TEST(testSequenceWindow);
    CPPUNIT_TEST(testPayloadLimit);
    CPPUNIT_TEST(testStatePayloadEnvelope);
    CPPUNIT_TEST(testRejectsInvalidStatePayload);
    CPPUNIT_TEST(testOverlappingEncodeBuffers);
    CPPUNIT_TEST(testBoundedSequenceTable);
    CPPUNIT_TEST(testTlvFields);
    CPPUNIT_TEST(testRejectsMalformedTlvFields);
    CPPUNIT_TEST(testWorldSchemaIdentifiers);
    CPPUNIT_TEST(testValidateStatePayload);
    CPPUNIT_TEST(testGoldenPoseStatePayload);
    CPPUNIT_TEST(testGoldenControlsPayload);
    CPPUNIT_TEST(testProfileBoundComponentValidation);
    CPPUNIT_TEST(testWorldComponentSemanticValidation);
    CPPUNIT_TEST(testControlFrameCodec);
    CPPUNIT_TEST(testContentStreamHeaderCodec);
    CPPUNIT_TEST_SUITE_END();

public:
    void testRoundTrip();
    void testGoldenWireVector();
    void testDeterministicRoundTripSweep();
    void testRejectsMalformedPackets();
    void testSequenceWraparound();
    void testSequenceWindow();
    void testPayloadLimit();
    void testStatePayloadEnvelope();
    void testRejectsInvalidStatePayload();
    void testOverlappingEncodeBuffers();
    void testBoundedSequenceTable();
    void testTlvFields();
    void testRejectsMalformedTlvFields();
    void testWorldSchemaIdentifiers();
    void testValidateStatePayload();
    void testGoldenPoseStatePayload();
    void testGoldenControlsPayload();
    void testProfileBoundComponentValidation();
    void testWorldComponentSemanticValidation();
    void testControlFrameCodec();
    void testContentStreamHeaderCodec();
};
