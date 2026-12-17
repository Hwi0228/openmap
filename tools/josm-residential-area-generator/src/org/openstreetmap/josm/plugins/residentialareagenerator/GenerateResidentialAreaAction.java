package org.openstreetmap.josm.plugins.residentialareagenerator;

import java.awt.event.ActionEvent;
import java.util.ArrayList;
import java.util.List;
import javax.swing.AbstractAction;
import javax.swing.JComboBox;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JSpinner;
import javax.swing.SpinnerNumberModel;

import org.openstreetmap.josm.command.SequenceCommand;
import org.openstreetmap.josm.data.UndoRedoHandler;
import org.openstreetmap.josm.data.osm.DataSet;
import org.openstreetmap.josm.data.osm.Way;
import org.openstreetmap.josm.gui.MainApplication;
import org.openstreetmap.josm.gui.layer.OsmDataLayer;

public final class GenerateResidentialAreaAction extends AbstractAction {
    private static final long serialVersionUID = 1L;

    public GenerateResidentialAreaAction() {
        super("주거단지 자동 생성");
    }

    @Override
    public void actionPerformed(ActionEvent event) {
        OsmDataLayer layer = MainApplication.getLayerManager().getEditLayer();
        if (layer == null) {
            warn("편집 가능한 데이터 레이어가 없습니다.");
            return;
        }
        DataSet data = layer.getDataSet();
        List<Way> boundaries = new ArrayList<>();
        for (var primitive : data.getSelected()) {
            if (primitive instanceof Way way && way.isClosed() && way.getNodesCount() >= 4) {
                boundaries.add(way);
            }
        }
        if (boundaries.size() != 1) {
            warn("단지 경계로 사용할 닫힌 Way 하나만 선택해 주세요.");
            return;
        }

        Way boundary = boundaries.get(0);
        JComboBox<PlanType> type = new JComboBox<>(PlanType.values());
        JSpinner gap = new JSpinner(new SpinnerNumberModel(8, 3, 20, 1));
        JPanel panel = new JPanel();
        panel.add(new JLabel("단지 유형"));
        panel.add(type);
        panel.add(new JLabel("건물 간격(m)"));
        panel.add(gap);
        if (JOptionPane.showConfirmDialog(MainApplication.getMainFrame(), panel,
                "주거단지 생성 설정", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION) return;

        PlanType plan = (PlanType) type.getSelectedItem();
        LayoutGenerator.Result result = LayoutGenerator.generate(boundary, plan, (int) gap.getValue(), data);
        if (result.commands.isEmpty()) {
            warn("영역이 너무 작거나 배치 가능한 공간이 없습니다.");
            return;
        }
        String preview = "생성 미리보기\n\n유형: " + plan.label
            + "\n건물: " + result.buildings
            + "\n도로: " + result.roads
            + "\n보행로: " + result.footways
            + "\n주차장: " + result.parking
            + "\n녹지: " + result.green
            + "\n놀이터: " + result.playgrounds
            + "\n\n결과는 실제 현황을 보증하지 않는 초안입니다. 검토 후 사용하세요.";
        if (JOptionPane.showConfirmDialog(MainApplication.getMainFrame(), preview,
                "생성 결과 확인", JOptionPane.OK_CANCEL_OPTION, JOptionPane.WARNING_MESSAGE) != JOptionPane.OK_OPTION) return;

        UndoRedoHandler.getInstance().add(new SequenceCommand("주거단지 자동 생성", result.commands));
        data.setSelected(result.createdWays);
    }

    private static void warn(String message) {
        JOptionPane.showMessageDialog(MainApplication.getMainFrame(), message,
                "주거단지 자동 생성", JOptionPane.WARNING_MESSAGE);
    }
}
