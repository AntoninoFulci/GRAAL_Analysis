*     FLUKA 4-5.2 USERDUMP callback interface. All quantities are in
*     native units (cm, GeV, s). USERDUMP WHAT(3)=0, WHAT(4)=1.
      SUBROUTINE MGDRAW ( ICODE, MREG )
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'iounit.inc'
      INCLUDE 'caslim.inc'
      INCLUDE 'flkstk.inc'
      INCLUDE 'flkmat.inc'
      INCLUDE 'paprop.inc'
      INCLUDE 'trackr.inc'
      INTEGER KIND
      INTEGER*8 GRAAL_ORIGIN
      COMMON /GRSRC/ GRAAL_ORIGIN
      DOUBLE PRECISION DEPOSIT, CHARGE
      CHARACTER*8 REGION_NAME
*
*     Continuous losses. DTRACK and ENDRAW represent disjoint losses.
*     A subsegment time is unavailable; record the callback track age.
      DEPOSIT = ZERZER
      DO I = 1, MTRACK
         DEPOSIT = DEPOSIT + DTRACK(I)
      END DO
      CALL GRAALSCORE ( NCASE, 1, ISPUSR(MKBMX2), MREG, JTRACK,
     &     CHARGE(JTRACK,J0TRCK), DEPOSIT,
     &     XTRACK(0), YTRACK(0), ZTRACK(0),
     &     XTRACK(NTRACK), YTRACK(NTRACK), ZTRACK(NTRACK), ATRACK,
     &     ICODE, MREG, MREG, DEPOSIT, WTRACK )
      RETURN
*
*     Zero-energy entry, recorded even if the region has no deposit.
      ENTRY BXDRAW ( ICODE, MREG, NEWREG, XSCO, YSCO, ZSCO )
      IF ( MREG .NE. NEWREG .AND. NEWREG .GT. 0 )
     &   CALL GRAALSCORE ( NCASE, 3, ISPUSR(MKBMX2), NEWREG, JTRACK,
     &     CHARGE(JTRACK,J0TRCK), ZERZER, XSCO, YSCO, ZSCO,
     &     XSCO, YSCO, ZSCO, ATRACK,
     &     ICODE, MREG, NEWREG, ZERZER, WTRACK )
      RETURN
*
*     Remove escape/time-kill bookkeeping from material energy.
      ENTRY ENDRAW ( ICODE, MREG, RULL, XSCO, YSCO, ZSCO )
      KIND = 2
      DEPOSIT = RULL
      IF ( ICODE .EQ. 14 .OR. ICODE .EQ. 15 .OR.
     &     ICODE .EQ. 23 .OR. ICODE .EQ. 24 .OR.
     &     ICODE .EQ. 32 .OR. ICODE .EQ. 33 .OR.
     &     ICODE .EQ. 40 .OR. ICODE .EQ. 41 .OR.
     &     ICODE .EQ. 51 .OR. ICODE .EQ. 52 ) THEN
         KIND = 4
         DEPOSIT = ZERZER
      END IF
      CALL GRAALSCORE ( NCASE, KIND, ISPUSR(MKBMX2), MREG, JTRACK,
     &     CHARGE(JTRACK,J0TRCK), DEPOSIT, XSCO, YSCO, ZSCO,
     &     XSCO, YSCO, ZSCO, ATRACK,
     &     ICODE, MREG, MREG, RULL, WTRACK )
      RETURN
*
      ENTRY EEDRAW ( ICODE )
      CALL GRAALEND ( NCASE, ICODE )
      RETURN
*
      ENTRY SODRAW
      IF ( NCASE .EQ. 1 ) THEN
         DO I = 1, NREGS
            CALL GEOR2N ( I, REGION_NAME, IERR )
            IF ( IERR .NE. 0 ) CALL FLABRT ( 'GRAAL', 'Region name' )
            CALL GRAALREGION ( I, REGION_NAME )
         END DO
      END IF
      CALL GRAALBEGIN ( NCASE, GRAAL_ORIGIN )
      DO I = 1, NPFLKA
         CALL GRAALBIRTH ( ISPARK(MKBMX2,I), 0, ILOFLK(I),
     &        1, -1, 1, XFLK(I), YFLK(I), ZFLK(I), AGESTK(I) )
         CALL SOURCEFILL ( NCASE, ILOFLK(I), TKEFLK(I), PMOFLK(I),
     &        XFLK(I), YFLK(I), ZFLK(I), TXFLK(I), TYFLK(I),
     &        TZFLK(I), WTFLK(I) )
      END DO
      RETURN
*
      ENTRY USDRAW ( ICODE, MREG, XSCO, YSCO, ZSCO )
*     Interaction evidence only. Hook order differs for EM processes;
*     genealogy is therefore recorded by stack hooks, never USDRAW latches.
      CALL GRAALSCORE ( NCASE, 5, ISPUSR(MKBMX2), MREG, JTRACK,
     &     CHARGE(JTRACK,J0TRCK), ZERZER, XSCO, YSCO, ZSCO,
     &     XSCO, YSCO, ZSCO, ATRACK, ICODE, MREG, MREG, ZERZER,
     &     WTRACK )
      RETURN
      END
*
      DOUBLE PRECISION FUNCTION CHARGE ( PARTICLE, ATTRIBUTED )
      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'paprop.inc'
      INTEGER PARTICLE, ATTRIBUTED, ID
      ID = PARTICLE
      IF ( ID .LT. -6 .OR. ID .GT. NALLWP ) ID = ATTRIBUTED
      CHARGE = ZERZER
      IF ( ID .GE. -6 .AND. ID .LE. NALLWP ) CHARGE = ICHRGE(ID)
      RETURN
      END
