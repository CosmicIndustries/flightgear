/*
 * SPDX-License-Identifier: GPL-2.0-or-later
 */

#include "test_vpbLodRange.hxx"

#include <cmath>
#include <limits>

#include <osg/Group>
#include <osg/PagedLOD>

#include <Scenery/vpbLodRange.hxx>

namespace
{
osg::ref_ptr<osg::PagedLOD> makePagedLOD(float radius, float minimumM, float maximumM)
{
    osg::ref_ptr<osg::PagedLOD> node = new osg::PagedLOD;
    node->setCenterMode(osg::LOD::USER_DEFINED_CENTER);
    node->setCenter(osg::Vec3(0.0f, 0.0f, 0.0f));
    node->setRadius(radius);
    node->addChild(new osg::Group, minimumM, maximumM);
    return node;
}
}

void VPBLodRangeTests::testExtendsOnlyLargeDistancePagedLODs()
{
    osg::ref_ptr<osg::Group> root = new osg::Group;
    osg::ref_ptr<osg::PagedLOD> terrain = makePagedLOD(50000.0f, 0.0f, 10000.0f);
    terrain->addChild(new osg::Group, 10000.0f, 20000.0f);
    osg::ref_ptr<osg::PagedLOD> largeSubtile = makePagedLOD(25000.0f, 0.0f, 15000.0f);
    osg::ref_ptr<osg::PagedLOD> smallObject = makePagedLOD(500.0f, 0.0f, 20000.0f);
    osg::ref_ptr<osg::PagedLOD> pixelLOD = makePagedLOD(50000.0f, 0.0f, 20000.0f);
    pixelLOD->setRangeMode(osg::LOD::PIXEL_SIZE_ON_SCREEN);

    root->addChild(terrain.get());
    root->addChild(largeSubtile.get());
    root->addChild(smallObject.get());
    root->addChild(pixelLOD.get());

    const std::size_t updated =
        flightgear::extendTerrainPagedLODRanges(root.get(), 600000.0f, 20000.0f);

    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(2), updated);

    float minimumM = 0.0f;
    float maximumM = 0.0f;
    terrain->getRange(0, minimumM, maximumM);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(10000.0, maximumM, 0.01);
    terrain->getRange(1, minimumM, maximumM);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(600000.0, maximumM, 0.01);

    largeSubtile->getRange(0, minimumM, maximumM);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(600000.0, maximumM, 0.01);
    smallObject->getRange(0, minimumM, maximumM);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(20000.0, maximumM, 0.01);
    pixelLOD->getRange(0, minimumM, maximumM);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(20000.0, maximumM, 0.01);
}

void VPBLodRangeTests::testDoesNotShortenAnExistingFarRange()
{
    osg::ref_ptr<osg::PagedLOD> terrain = makePagedLOD(50000.0f, 0.0f, 600000.0f);
    const std::size_t updated =
        flightgear::extendTerrainPagedLODRanges(terrain.get(), 300000.0f, 10000.0f);

    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(0), updated);
    float minimumM = 0.0f;
    float maximumM = 0.0f;
    terrain->getRange(0, minimumM, maximumM);
    CPPUNIT_ASSERT_DOUBLES_EQUAL(600000.0, maximumM, 0.01);
}

void VPBLodRangeTests::testRejectsInvalidInputs()
{
    osg::ref_ptr<osg::PagedLOD> terrain = makePagedLOD(50000.0f, 0.0f, 20000.0f);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(0),
        flightgear::extendTerrainPagedLODRanges(nullptr, 600000.0f, 10000.0f));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(0),
        flightgear::extendTerrainPagedLODRanges(
            terrain.get(), std::numeric_limits<float>::quiet_NaN(), 10000.0f));
}
