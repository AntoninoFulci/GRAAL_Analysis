*
*=== stuprf ===========================================================*
*
      SUBROUTINE STUPRF ( IJ, MREG, XX, YY, ZZ, NPSECN, NPPRMR )

      INCLUDE 'dblprc.inc'
      INCLUDE 'dimpar.inc'
      INCLUDE 'iounit.inc'
*
*----------------------------------------------------------------------*
*                                                                      *
*     Copyright (C) 2003-2019:  CERN & INFN                            *
*     All Rights Reserved.                                             *
*                                                                      *
*     SeT User PRoperties for Fluka particles:                         *
*                                                                      *
*     Created on  09 October 1997  by    Alfredo Ferrari & Paola Sala  *
*                                                   Infn - Milan       *
*                                                                      *
*----------------------------------------------------------------------*
*
      INCLUDE 'evtflg.inc'
      INCLUDE 'flkstk.inc'
      INCLUDE 'trackr.inc'
*
*     Slot 1 is direct parent; final slot remains native current ID.
      LOUSE   (NPFLKA)  = LLOUSE
      DO 100 ISPR = 1, MKBMX1
         SPAREK (ISPR,NPFLKA) = SPAUSR (ISPR)
  100 CONTINUE
      DO 200 ISPR = 1, MKBMX2
         ISPARK (ISPR,NPFLKA) = ISPUSR (ISPR)
  200 CONTINUE
*  Increment the track number and put it into the last flag:
      IF ( NPSECN .GT. NPPRMR ) THEN
         IF ( NTRCKS .EQ. 2000000000 ) NTRCKS = -2000000000
         NTRCKS = NTRCKS + 1
         ISPARK (MKBMX2,NPFLKA) = NTRCKS
         ISPARK (1,NPFLKA) = ISPUSR(MKBMX2)
*        Position is supplied to STUPRF. Age/species stack readiness is
*        not guaranteed here: keep birth time unavailable, process -1.
         CALL GRAALBIRTH ( NTRCKS, ISPUSR(MKBMX2), 0, 2, -1, 0,
     &                    XX, YY, ZZ, ZERZER )
      END IF
      RETURN
*=== End of subroutine Stuprf =========================================*
      END

